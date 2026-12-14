"""Persistent user files. All update probes operate on private copies."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time
from types import SimpleNamespace

from .connectors import load_sources
from .mapping import Mapping, Policy, PROFILES, RequestData, calculate, demo_request
from .store import Records
from .tables import Invalid, parse_json

DB = "decisions.sqlite3"
FILES = ("profiles.json", "mappings.json", "sources.toml", "selection.json")
MARGIN = 8 << 20


def data_home():
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "DepositRenewalLab"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/DepositRenewalLab"
    base = Path(os.getenv("XDG_DATA_HOME", ""))
    return (base if base.is_absolute() else Path.home() / ".local" / "share") / "deposit-renewal-lab"


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def write_json(path, value):
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
    if len(raw) > 65536:
        raise Invalid("Ayar dosyası 64 KiB sınırını aşıyor.")
    atomic(path, raw)


def appearance(home, value=None):
    """Only three presentation values may cross ports. Never store connection details."""
    path=home/"appearance.json"
    options={"lang":("en","tr"),"theme":("light","dark"),"motion":("full","quiet")}
    def valid(obj):
        return isinstance(obj,dict) and obj.keys()==options.keys() and all(
            obj[k] in choices for k,choices in options.items())
    if value is None:
        try:
            stored=parse_json(read_small(path))
            return stored if valid(stored) else {}
        except (OSError,ValueError,Invalid):
            return {}
    if not valid(value):
        raise Invalid("appearance")
    write_json(path,value)
    return value


def read_small(path):
    with path.open("rb") as f:
        raw = f.read(65537)
    if len(raw) > 65536:
        raise Invalid("Ayar dosyası 64 KiB sınırını aşıyor.")
    return raw


def validate_settings(name, value):
    if name == "selection.json":
        if (not isinstance(value, dict) or set(value) != {"profile", "source", "mapping"}
                or not all(isinstance(v, str) and len(v) <= 120 for v in value.values())):
            raise Invalid("Başlatma ayarları geçersiz.")
        return value
    if not isinstance(value, list) or len(value) > 100:
        raise Invalid("En fazla 100 profil içeren bir JSON listesi seçin.")
    seen = set(PROFILES) if name == "profiles.json" else set()
    for item in value:
        if not isinstance(item, dict):
            raise Invalid("Profil nesnesi bekleniyor.")
        key = item.get("name")
        if (not isinstance(key, str) or not 1 <= len(key) <= 40 or key.strip() != key
                or not key.isprintable() or key in seen):
            raise Invalid("Profil adı eksik veya çakışıyor.")
        seen.add(key)
        fields = {k:v for k,v in item.items() if k != "name"}
        if name == "profiles.json":
            policy = Policy.model_validate(fields)
            calculate(RequestData(**(demo_request() | {"profile":"custom","custom":policy})), None)
        elif name == "mappings.json":
            m = Mapping.model_validate(fields)
            names = [*m.columns.values(), *m.ignored]
            if not all(n.strip() and n.isprintable() for n in names):
                raise Invalid("Geçersiz sütun adı.")
            m.check(SimpleNamespace(columns=names))
        else:
            raise Invalid("Bilinmeyen ayar.")
    return value


def settings(home, name):
    path = home / name
    if not path.exists():
        return {} if name == "selection.json" else []
    return validate_settings(name, parse_json(read_small(path)))


def import_settings(home, name, path):
    if name not in FILES[:3]:
        raise Invalid("İçe aktarma türü geçersiz.")
    raw = read_small(path)
    if name == "sources.toml":
        with tempfile.TemporaryDirectory(dir=home) as d:
            check = Path(d) / name
            check.write_bytes(raw)
            load_sources(check)
        atomic(home / name, raw)
    else:
        # Append only. Never replace an existing profile on a name collision.
        new = validate_settings(name, parse_json(raw))
        write_json(home / name, validate_settings(name, settings(home, name) + new))


def sources(home):
    path = home / "sources.toml"
    return load_sources(path if path.exists() else None)


def initial(home, profile):
    demo = demo_request()
    if profile in PROFILES:
        return demo | {"profile": profile}
    for item in settings(home, "profiles.json"):
        if item["name"] == profile:
            return demo | {"profile":"custom", "custom":{k:v for k,v in item.items() if k != "name"}}
    raise Invalid("Seçilen profil bulunamadı.")


def ensure_space(path, needed):
    if shutil.disk_usage(path).free < needed + MARGIN:
        raise Invalid("Yeterli boş alan yok. Yedekleri kontrol edip yeniden deneyin.")


def backup_size(home, db):
    files = [db, Path(str(db)+"-wal"), *(home / n for n in FILES)]
    return sum(p.stat().st_size for p in files if p.exists()) + (128 << 10)


def inspect_db(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=3)) as c:
        if c.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise Invalid("SQLite bütünlük denetimi başarısız.")
        count = c.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
        sample = c.execute("SELECT id,payload FROM decisions ORDER BY id LIMIT 3").fetchall()
        return count, [(k, hashlib.sha256(p.encode()).hexdigest()) for k,p in sample]


def copy_db(src, dst):
    deadline = time.monotonic() + 60
    def progress(*_):
        if time.monotonic() > deadline:
            raise Invalid("Depo meşgul. Diğer yazıcıları kapatın.")
    with closing(sqlite3.connect(src.resolve().as_uri()+"?mode=ro", uri=True)) as old, \
            closing(sqlite3.connect(dst)) as new:
        old.backup(new, pages=256, progress=progress)
    if inspect_db(src) != inspect_db(dst):
        raise Invalid("Karar kopyası doğrulanamadı. Diğer yazıcıları kapatın.")


def verify_copy(folder):
    db = folder / DB
    records = Records(db)
    count, sample = inspect_db(db)
    for key, _ in sample:
        records.get(key)
    for name in FILES:
        if name != "sources.toml":
            settings(folder, name)
    sources(folder)
    return count


def fingerprint(folder):
    return inspect_db(folder / DB), {n:hashlib.sha256(read_small(folder/n)).hexdigest()
                                     for n in FILES if (folder/n).exists()}


def backup(home, db):
    ensure_space(home, backup_size(home, db))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%fZ")
    target = home / "backups" / stamp
    target.parent.mkdir(exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        out = Path(tmp) / "copy"
        out.mkdir(mode=0o700)
        if db.exists():
            copy_db(db, out / DB)
        for name in FILES:
            if (home / name).exists():
                atomic(out / name, read_small(home / name))
        verify_copy(out)
        out.rename(target)
    return target


def migrate_legacy(home, legacy):
    db = home / DB
    if legacy.is_file() and not db.exists():
        ensure_space(home, backup_size(home, legacy))
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            copy_db(legacy, Path(tmp) / DB)
            verify_copy(Path(tmp))
            if not db.exists():
                (Path(tmp) / DB).rename(db)
    return db


@contextmanager
def single_instance(home):
    """OS lock survives neither crashes nor logout. Second launch queues focus only."""
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (home / "session.lock").open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            (home / "focus").touch()
            yield False
        else:
            yield True
