"""Explicit, authenticated release checks. No import-time network or installation."""
from dataclasses import dataclass
from hashlib import sha256
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request
import zipfile

from . import __version__
from .tables import Invalid, parse_json
from .workspace import atomic, backup, backup_size, ensure_space, fingerprint, read_small

REPO = "canyrtcn/deposit-renewal-lab"
API = "https://api.github.com/repos/" + REPO + "/releases/"
CDN = {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
LIMIT = 32 << 20
PIN = Path(__file__).with_name("release.pub")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAC_ROOT = "Deposit Renewal Lab.app/Contents/Resources/"


def require(ok, message="Sürüm doğrulanamadı. Güncelleme durdu."):
    if not ok:
        raise Invalid(message)


def version(value):
    require(isinstance(value, str) and re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}",value))
    return tuple(map(int, value.split(".")))


def target():
    system = {"win32":"windows","darwin":"macos","linux":"linux"}.get(sys.platform)
    cpu = {"amd64":"x86_64","x86_64":"x86_64","arm64":"arm64","aarch64":"arm64"}.get(platform.machine().lower())
    require(system and cpu and sys.maxsize > 2**32, "Desteklenmeyen platform.")
    return system + "-" + cpu


def root_in(folder, os_id):
    return folder / MAC_ROOT if os_id.startswith("macos-") else folder


def canonical(doc):
    return json.dumps(doc,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()


def verify(raw, public, os_id):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        envelope = parse_json(raw)
        require(set(envelope) == {"release","signature"})
        doc = envelope["release"]
        Ed25519PublicKey.from_public_bytes(public).verify(bytes.fromhex(envelope["signature"]),canonical(doc))
        require(set(doc) == {"repo","target","version","size","unpacked","sha256","files","notes"})
        require(doc["repo"] == REPO and doc["target"] == os_id)
        version(doc["version"])
        require(type(doc["size"]) is int and 0 < doc["size"] <= LIMIT)
        require(type(doc["unpacked"]) is int and 0 < doc["unpacked"] <= LIMIT*3)
        require(re.fullmatch("[0-9a-f]{64}",doc["sha256"]))
        require(isinstance(doc["notes"],str) and len(doc["notes"]) <= 800)
        require(isinstance(doc["files"],dict) and 1 <= len(doc["files"]) <= 300)
        for path, digest in doc["files"].items():
            safe_name(path)
            require(re.fullmatch("[0-9a-f]{64}",digest))
        return doc
    except (InvalidSignature, KeyError, TypeError, ValueError):
        raise Invalid("Manifest imzası, içerik veya hedef platform geçersiz.") from None


def safe_name(name):
    require(len(name) <= 180)
    for part in name.split("/"):
        require(re.fullmatch(r"[A-Za-z0-9_. -]+",part) and not part.endswith((" ", "."))
                and not part.startswith(" ") and part not in (".","..")
                and not re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])",part.split(".")[0]),
                "Güvensiz arşiv yolu.")


class Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urlsplit(newurl)
        require(dest.scheme == "https" and dest.netloc in CDN and not dest.fragment,
                "Yönlendirme güvenli dağıtım kökeninde değil.")
        return Request(newurl, headers={"Accept":"application/octet-stream"})


class GitHub:
    def __init__(self):
        self._base = API
        self._client = build_opener(ProxyHandler({}),Redirects())

    def get(self, route, output, expected=None):
        require(route == "latest" or re.fullmatch(r"assets/[1-9][0-9]*", route))
        media = "application/octet-stream" if expected else "application/vnd.github+json"
        request = Request(self._base + route,headers={"Accept":media,"User-Agent":"deposit-renewal-lab"})
        digest, size, deadline = sha256(), 0, time.monotonic()+60
        with self._client.open(request, timeout=8) as reply:
            require(reply.status == 200 and not reply.headers.get("Content-Encoding"))
            while chunk := reply.read1(65536):
                size += len(chunk)
                require(size <= (expected["size"] if expected else 1<<20) and time.monotonic()<deadline)
                digest.update(chunk)
                output.write(chunk)
        if expected:
            require(size == expected["size"] and "sha256:"+digest.hexdigest() == expected["digest"],
                    "İndirme eksik veya dosya özeti hatalı.")


def asset(release, filename, limit):
    matches = [a for a in release["assets"] if a["name"] == filename]
    require(len(matches)==1, "Bu platform için tekil sürüm dosyası yok.")
    a = matches[0]
    require(type(a["id"]) is int and a["id"] > 0 and a["state"] == "uploaded")
    require(type(a["size"]) is int and 0 < a["size"] <= limit)
    require(re.fullmatch("sha256:[0-9a-f]{64}",a.get("digest") or ""))
    return a


@dataclass(frozen=True)
class Plan:
    raw: bytes
    package: dict
    doc: dict
    space: int


def needed(doc, home, db):
    # ZIP, extracted code, backups and a separate migration rehearsal (all on home).
    return doc["size"] + doc["unpacked"] + 3*backup_size(home,db) + len(doc["files"])*8192


def extract(path, folder, doc):
    seen, total = set(), 0
    with zipfile.ZipFile(path) as z:
        require(len(z.infolist()) == len(doc["files"]))
        for info in z.infolist():
            name = info.filename
            safe_name(name)
            mode = info.external_attr >> 16
            require(name == info.orig_filename and name in doc["files"] and name.lower() not in seen)
            require(stat.S_IFMT(mode) in (0,stat.S_IFREG) and not info.flag_bits & 1)
            require(info.compress_type in {zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED})
            seen.add(name.lower())
            total += info.file_size
            require(total <= doc["unpacked"])
            dst = folder / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, dst.open("xb") as out:
                shutil.copyfileobj(src, out, length=65536)
            require(dst.stat().st_size == info.file_size and file_hash(dst) == doc["files"][name])
            if mode & 0o111:
                dst.chmod(0o755)
    require(total == doc["unpacked"])


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def probe(root, data, expected):
    """A fresh isolated interpreter, no shell, no browser, no production writes."""
    result = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(root/"start.py"),
                             "--probe",str(data),expected],cwd=root, timeout=40,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=FLAGS)
    require(result.returncode == 0, "Yeni sürüm sağlık sınamasını geçemedi.")


class Updater:
    def __init__(self, home, db, *, client=None, public=None):
        self.home, self.db = home, db
        self.api = client or GitHub()
        self.public = public if public is not None else bytes.fromhex(PIN.read_text("ascii").strip())
        self.os_id = target()
        self.marker = home / "active"

    def check(self):
        buf = io.BytesIO()
        self.api.get("latest",buf)
        try:
            rel = parse_json(buf.getvalue())
            require(rel["draft"] is False and rel["prerelease"] is False)
            tag = rel["tag_name"]
            require(isinstance(tag,str) and tag.startswith("v"))
            ver = version(tag[1:])
            if ver == version(__version__):
                return None
            require(ver > version(__version__), "Eski sürüme geçiş engellendi.")
            name = "lab-" + self.os_id
            manifest = asset(rel,name+".json",65536)
            pkg = asset(rel,name+".zip",LIMIT)
            buf = io.BytesIO()
            self.api.get("assets/"+str(manifest["id"]),buf,manifest)
            raw = buf.getvalue()
            doc = verify(raw,self.public,self.os_id)
            require(doc["version"] == tag[1:] and doc["size"] == pkg["size"]
                    and "sha256:"+doc["sha256"] == pkg["digest"])
            space = needed(doc,self.home,self.db)
            ensure_space(self.home,space)
            return Plan(raw,pkg,doc,space)
        except (TypeError, KeyError, AttributeError):
            raise Invalid("Sürüm yanıtı okunamadı.") from None

    def resolve(self, name):
        version(name)
        path = self.home / "versions" / name
        doc = verify(read_small(path/"manifest.json"),self.public,self.os_id)
        require(doc["version"] == name and version(name) > version(__version__))
        code = path / "payload"
        files = set()
        for p in code.rglob("*"):
            require(not p.is_symlink() and not p.is_junction())
            if p.is_file():
                key = p.relative_to(code).as_posix()
                require(key in doc["files"] and file_hash(p) == doc["files"][key])
                files.add(key)
        require(files == set(doc["files"]))
        return root_in(code,self.os_id)

    def install(self, plan):
        doc = verify(plan.raw,self.public,self.os_id)
        name = doc["version"]
        require(version(name)>version(__version__) and doc == plan.doc)
        dest = self.home / "versions" / name
        dest.parent.mkdir(exist_ok=True,mode=0o700)
        old = read_small(self.marker) if self.marker.exists() else None
        if old:
            require(version(name)>version(old.decode("ascii")))
        require(not dest.exists(), "Bu sürüm dizini zaten mevcut.")
        require(needed(doc,self.home,self.db) <= plan.space,
                "Yedek boyutu değişti. Güncellemeyi yeniden denetleyin.")
        ensure_space(self.home,needed(doc,self.home,self.db))
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            temp = Path(tmp)
            archive, staged = temp/"update.zip", temp/"staged"
            with archive.open("xb") as f:
                self.api.get("assets/"+str(plan.package["id"]),f,plan.package)
            require(archive.stat().st_size == doc["size"] and file_hash(archive)==doc["sha256"])
            extract(archive,staged/"payload",doc)
            atomic(staged/"manifest.json",plan.raw)
            root = root_in(staged/"payload",self.os_id)
            require((root/"start.py").is_file() and
                    bytes.fromhex((root/"deposit_renewal/release.pub").read_text("ascii"))==self.public)
            saved = backup(self.home,self.db)
            test = temp/"rehearsal"
            shutil.copytree(saved,test)
            expected = fingerprint(saved)
            probe(root,test,name)
            require(fingerprint(test)==expected, "Göç denetimi başarısız.")
            # Validate the installed path using a fresh copy, before committing
            # the active pointer. Even a failed pointer write leaves the old one.
            shutil.rmtree(test)
            shutil.copytree(saved,test)
            staged.rename(dest)
            try:
                probe(self.resolve(name),test,name)
                require(fingerprint(test)==expected, "Geçiş sonrası kayıtlar değişti.")
                atomic(self.marker,name.encode("ascii"))
            except BaseException:
                dest.rename(staged)
                raise
        return saved
