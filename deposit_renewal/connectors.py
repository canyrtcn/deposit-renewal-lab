"""Only operator-registered sources. No user-supplied URL, SQL, file path or secret."""

from contextlib import closing, contextmanager, AbstractContextManager
from datetime import date
from decimal import Decimal
from itertools import chain
import http.client
import os
from pathlib import Path
import re
import sqlite3
import ssl
import tomllib
import time
from typing import Protocol
from urllib.parse import urlencode, urlsplit

from .tables import BATCH, Invalid, MAX_BYTES, MAX_ROWS, Table, parse_json, read_stream, spool, table
from .record import _digest

NAME = re.compile(r"[a-zA-Z][a-zA-Z_0-9]{0,47}")
ENV = re.compile(r"[A-Z][A-Z0-9_]{1,63}")
SQL_KINDS = ("postgresql", "mssql", "oracle")
CONFIG_KEYS = {
    "sqlite": {"path_env", "relation", "date_column"},
    "rest": {"url_env"},
    **{k: {"dsn_env", "relation", "date_column"} for k in SQL_KINDS},
}


class ResultCursor(Protocol):
    description: tuple

    def execute(self, sql: str, parameters: tuple) -> object: ...
    def fetchmany(self, size: int) -> list[tuple]: ...


class ReadOnlyAdapter(Protocol):
    """Driver resolves the DSN from the named variable, verifies TLS and read-only
    permissions BEFORE yielding a cursor, with a timeout, rollback and close on exit.
    Must fail closed if the read-only contract cannot be satisfied.
    """
    def open_readonly(self, *, dsn_env: str, timeout: int) -> AbstractContextManager[ResultCursor]: ...


class _BoundSelect:
    """The only statement shape supported by the enterprise source contract."""
    pattern = re.compile(r'SELECT \* FROM "[a-zA-Z][a-zA-Z_0-9]{0,47}" WHERE '
                         r'"[a-zA-Z][a-zA-Z_0-9]{0,47}" = (?:%s|\?|:1)')

    def __init__(self, cursor):
        self._cursor = cursor

    @property
    def description(self):
        return self._cursor.description

    def execute(self, sql, parameters):
        if (not self.pattern.fullmatch(sql) or type(parameters) is not tuple
                or len(parameters)!=1 or type(parameters[0]) is not date):
            raise Invalid("Yalnızca kayıtlı görünüm ve bağlı tarih parametresi kullanılabilir.")
        self._cursor.execute(sql,parameters)

    def fetchmany(self, size):
        return self._cursor.fetchmany(size)


class ManagedReadOnlyAdapter:
    """Operator injects a DB-API connection factory and a driver-specific check.
    Check must attest to read-only privileges, TLS and native statement timeout.
    """

    def __init__(self, connect, verify):
        self.connect, self.verify = connect, verify

    @contextmanager
    def open_readonly(self, *, dsn_env, timeout):
        with closing(self.connect(dsn_env=dsn_env, timeout=timeout)) as db:
            try:
                if self.verify(db, timeout) is not True:
                    raise Invalid("Salt okunur bağlantı güvencesi doğrulanamadı.")
                with closing(db.cursor()) as cursor:
                    yield _BoundSelect(cursor)
            finally:
                db.rollback()


def load_sources(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        with path.open("rb") as stream:
            obj = tomllib.load(stream)
        if set(obj) != {"sources"} or not isinstance(obj["sources"], dict):
            raise ValueError
        sources = obj["sources"]
        for name, config in sources.items():
            if not NAME.fullmatch(name) or not isinstance(config, dict):
                raise ValueError
            kind = config["kind"]
            keys = CONFIG_KEYS[kind] | {"kind"}
            if kind == "rest" and "token_env" in config:
                keys.add("token_env")
            if kind == "rest" and "page_key" in config:
                keys.add("page_key")
            if set(config) != keys:
                raise ValueError
            for key in keys - {"kind"}:
                pattern = ENV if key.endswith("_env") else NAME
                if not pattern.fullmatch(config[key]):
                    raise ValueError
        return sources
    except (OSError, KeyError, TypeError, ValueError):
        raise Invalid("Kaynak yapılandırması geçersiz. Alanları ve değişken adlarını doğrulayın.") from None


def _query(cursor, config, as_of: date, deadline) -> Table:
    kind = config["kind"]
    relation, column = config["relation"], config["date_column"]
    if not NAME.fullmatch(relation) or not NAME.fullmatch(column):
        raise Invalid("Geçersiz tablo veya tarih alanı.")
    param = {"postgresql": "%s", "sqlite": "?", "mssql": "?", "oracle": ":1"}[kind]
    # Identifiers are operator-owned and allowlisted, values are always bound.
    query = f'SELECT * FROM "{relation}" WHERE "{column}" = {param}'
    args = (as_of.isoformat() if kind == "sqlite" else as_of,)
    if kind == "sqlite":
        query += " LIMIT ?"
        args += (MAX_ROWS + 1,)

    def check_time():
        if time.monotonic() >= deadline:
            raise Invalid("Veritabanı okuma süresi aşıldı.")

    check_time()
    cursor.execute(query, args)
    check_time()
    names = [c[0] for c in cursor.description]
    if names.count(column) != 1:
        raise Invalid("Anlık görüntü tarih alanı bulunamadı.")
    idx = names.index(column)
    names.pop(idx)

    def records():
        while True:
            check_time()
            batch = cursor.fetchmany(BATCH)
            check_time()
            if not batch:
                return
            if len(batch)>BATCH:
                raise Invalid("Sürücü parça boyutu sınırını aştı.")
            for row in batch:
                if len(row) != len(names)+1 or row[idx] not in (as_of,as_of.isoformat()):
                    raise Invalid("Dönen SQL satırının tarihi veya şeması hatalı.")
                yield tuple(v for j, v in enumerate(row) if j != idx)
    return table(names, records())


def _sqlite(config, as_of: date) -> Table:
    path = Path(os.environ[config["path_env"]])
    if not path.is_absolute() or not path.is_file():
        raise Invalid("Kayıtlı SQLite kaynağı kullanılamıyor.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 32768)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 33)
        deadline = time.monotonic()+30
        db.set_progress_handler(lambda: int(time.monotonic() >= deadline),10000)
        return _query(db.cursor(), config, as_of, deadline)


def _rest(config, as_of: date) -> Table:
    url = urlsplit(os.environ[config["url_env"]])
    if (not url.hostname or url.username is not None or url.password is not None or
            url.query or url.fragment or "\\" in url.netloc or url.path.startswith("//")):
        raise Invalid("REST adresi sabit olmalı ve erişim bilgisi içermemelidir.")
    headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
    if url.scheme == "https":
        conn = http.client.HTTPSConnection(url.hostname, url.port, timeout=5,
                                           context=ssl.create_default_context())
        if "token_env" in config:
            token = os.environ[config["token_env"]]
            if not token or not token.isascii() or not token.isprintable():
                raise Invalid("REST erişim bilgisi geçersiz.")
            headers["Authorization"] = "Bearer " + token
    elif url.scheme == "http" and url.hostname == "127.0.0.1" and "token_env" not in config:
        conn = http.client.HTTPConnection("127.0.0.1", url.port, timeout=5)
    else:
        raise Invalid("REST için HTTPS gereklidir. Yalnız anahtarsız 127.0.0.1 testi istisnadır.")
    with closing(conn):
        if "page_key" in config:
            return _paged(conn,url.path or "/",headers,as_of.isoformat(),config["page_key"])
        query = urlencode({"as_of": as_of.isoformat()})
        conn.request("GET", (url.path or "/") + "?" + query, headers=headers)
        with conn.getresponse() as response:
            if (response.status != 200 or response.headers.get_content_type() != "application/json"
                    or response.getheader("Content-Encoding", "identity") != "identity"):
                raise Invalid("REST yanıtı kabul edilmedi. 200 ve JSON bekleniyor.")
            with spool() as stream:
                while chunk := response.read(65536):
                    if stream.tell() + len(chunk) > MAX_BYTES:
                        raise Invalid("REST yanıtı 32 MiB sınırını aşıyor.")
                    stream.write(chunk)
                if response.length:
                    raise Invalid("REST yanıtı tamamlanmadı.")
                return read_stream(stream, "json")


def _paged(conn, path, headers, day, key):
    """Fetch a bounded, ordered snapshot. A partial table is never exposed."""
    deadline = time.monotonic()+30
    marker = re.compile("[A-Za-z0-9_-]{1,128}")
    state = {}

    def rows():
        budget, count, last, seen = MAX_BYTES, 0, -1, set()
        params = {"as_of":day,"limit":BATCH}
        for page in range(1000):
            if time.monotonic() >= deadline:
                raise Invalid("REST sayfalama süresi aşıldı.")
            conn.request("GET",path+"?"+urlencode(params),headers=headers)
            with conn.getresponse() as res:
                if (res.status!=200 or res.headers.get_content_type()!="application/json"
                        or res.getheader("Content-Encoding","identity")!="identity"):
                    raise Invalid("REST sayfası okunamadı.")
                limit = min(budget,1024*1024)
                data = res.read(limit+1)
                if res.length or len(data)>limit or time.monotonic() >= deadline:
                    raise Invalid("REST sayfası eksik veya sınır aşıldı.")
                budget -= len(data)
            obj = parse_json(data,data=True)
            if type(obj) is not dict or set(obj)!={"as_of","snapshot","rows","next_cursor","total"}:
                raise Invalid("REST sayfa şeması hatalı.")
            snap, batch, cursor, total = (obj[k] for k in ("snapshot","rows","next_cursor","total"))
            if (obj["as_of"]!=day or not isinstance(snap,str) or not marker.fullmatch(snap)
                    or type(batch) is not list or not 1<=len(batch)<=BATCH
                    or not isinstance(total,Decimal) or not 1<=total<=MAX_ROWS or total!=int(total)):
                raise Invalid("REST sayfa kimliği, satır sayısı veya tarihi geçersiz.")
            if page==0:
                state.update(snapshot=snap,total=total)
            if (snap,total)!=(state["snapshot"],state["total"]):
                raise Invalid("REST anlık görüntüsü değişti.")
            for row in batch:
                if type(row) is not dict or key not in row:
                    raise Invalid("REST sıralama sütunu eksik.")
                current = row.pop(key)
                if (not isinstance(current,Decimal) or not last < current <= 2**63-1 or current!=int(current)):
                    raise Invalid("REST sayfa sırası veya benzersiz anahtar geçersiz.")
                last = current
                count += 1
                if count>total or set(row)!=set(state.setdefault("columns",tuple(row))):
                    raise Invalid("REST satır şeması veya toplamı değişti.")
                yield tuple(row[name] for name in state["columns"])
            if cursor is None:
                if count!=total:
                    raise Invalid("REST eksik sayfa döndürdü.")
                return
            if not isinstance(cursor,str) or not marker.fullmatch(cursor) or cursor in seen or count>=total:
                raise Invalid("REST devam işareti geçersiz.")
            seen.add(cursor)
            params.update(cursor=cursor,snapshot=snap)
        raise Invalid("REST sayfa sınırı aşıldı.")

    stream = rows()
    first = next(stream)
    data = table(state["columns"],chain((first,),stream))
    data.snapshot_sha256 = _digest(state["snapshot"])
    return data


def read_source(config: dict, as_of: date, drivers: dict[str, ReadOnlyAdapter]) -> Table:
    try:
        kind = config["kind"]
        if kind == "rest":
            return _rest(config, as_of)
        if kind == "sqlite":
            return _sqlite(config, as_of)
        if kind not in SQL_KINDS or kind not in drivers:
            raise Invalid("Bu kaynak için onaylanmış salt okunur sürücü etkin değil.")
        deadline = time.monotonic()+5
        with drivers[kind].open_readonly(dsn_env=config["dsn_env"], timeout=5) as cursor:
            return _query(cursor, config, as_of, deadline)
    except Invalid:
        raise
    except Exception:
        # Never propagate driver, HTTP or environment exceptions across the API.
        raise Invalid("Kaynak okunamadı. Bağlantıyı, yetkiyi ve tanımlı görünümü kontrol edin.") from None
