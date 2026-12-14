"""Bounded, streamable tabular sources. Keep Excel/Parquet dependencies optional."""
import csv
from contextlib import contextmanager
from tempfile import SpooledTemporaryFile
import sqlite3
import threading
import weakref
from decimal import Decimal
from hashlib import sha256
import io
import json
import re
from zipfile import ZipFile


MAX_BYTES = 32 * 1024 * 1024
MAX_ROWS = 500_000
BATCH = 512
MAX_COLUMNS = 32
MAX_EXPANDED = 16 * 1024 * 1024
MAX_CELL = 128
SENSITIVE = re.compile(
    r"(^|[^a-z])(password|passwd|parola|şifre|token|secret|authorization|api.?key|"
    r"username|kullanıcı|credential|connection.?string|tckn|iban)([^a-z]|$)", re.I)


class Invalid(ValueError):
    """Messages must never contain raw source values, paths or credentials."""


class Table:
    """Private, auto-deleting SQLite scratch database. No input is a SQL identifier."""

    def __init__(self, names):
        self.columns = names
        self.count = 0
        self.lock = threading.Lock()
        self.cached = None
        self.db = sqlite3.connect("", check_same_thread=False)
        self.close = weakref.finalize(self, self.db.close)
        self.db.executescript("""
            PRAGMA page_size=4096;
            PRAGMA max_page_count=16384;
            PRAGMA temp_store=FILE;
            PRAGMA cache_size=-1024;
            PRAGMA journal_mode=OFF;
        """)
        self.db.execute("CREATE TABLE data(" + ",".join(f"c{i}" for i in range(len(names))) + ")")

    def scan(self, group_index=None):
        sql = "SELECT rowid,* FROM data"
        if group_index is not None:
            if group_index not in range(len(self.columns)):
                raise Invalid("Grup sütunu bulunamadı.")
            sql += f" ORDER BY CAST(c{int(group_index)} AS TEXT)"
        cursor = self.db.execute(sql)
        try:
            while batch := cursor.fetchmany(BATCH):
                for row in batch:
                    yield row[0], tuple(Decimal(v.decode()) if isinstance(v, bytes) else v for v in row[1:])
        finally:
            cursor.close()


def _cell(value):
    if type(value) in (int, float):
        value = Decimal(str(value))
    if isinstance(value, Decimal):
        if not value.is_finite() or abs(value.as_tuple().exponent) > 32:
            raise Invalid("Sonlu ve geçerli sayı bekleniyor.")
    elif value is not None and not isinstance(value, str):
        raise Invalid("Yalnızca metin ve sayısal hücreler kabul edilir.")
    if len(str(value)) > MAX_CELL:
        raise Invalid("Hücre uzunluğu sınırı aşıldı.")
    if isinstance(value, Decimal):
        # BLOB distinguishes native numerics from locale-specific string cells.
        text = format(value, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return ("0" if not value else text).encode()
    return value


def table(columns, rows, raw=None) -> Table:
    names = tuple(columns)
    if not 1 <= len(names) <= MAX_COLUMNS:
        raise Invalid("1–32 sütun bekleniyor.")
    if any(type(k) is not str or not k or len(k) > 64 or k.strip() != k or
           not k.isprintable() or SENSITIVE.search(k) for k in names):
        raise Invalid("Boş, geçersiz veya hassas sütun başlığı. Yalnızca karar alanlarını sağlayın.")
    if len(set(k.casefold() for k in names)) != len(names):
        raise Invalid("Tekrarlanan sütun adı.")
    dest = Table(names)
    digest = sha256(json.dumps(names).encode())

    def validated():
        for i, row in enumerate(rows, 1):
            if i > MAX_ROWS:
                raise Invalid("500.000 satır sınırı aşıldı.")
            if len(row) != len(names):
                raise Invalid(f"Veri satırı {i}: sütun sayısı uyuşmuyor.")
            cells = tuple(_cell(c) for c in row)
            if raw is None:
                digest.update(json.dumps(cells, default=lambda x: {"decimal": x.decode()}).encode())
            dest.count = i
            yield cells

    try:
        dest.db.executemany("INSERT INTO data VALUES(" + ",".join("?" for _ in names) + ")", validated())
        dest.db.commit()
        if not dest.count:
            raise Invalid("Veri satırı bulunamadı.")
        dest.digest = raw or digest.hexdigest()
        return dest
    except sqlite3.Error:
        dest.close()
        raise Invalid("Geçici tablo sınırı (64 MiB) aşıldı veya disk kullanılamıyor.") from None
    except BaseException:
        dest.close()
        raise


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Invalid("Tekrarlanan JSON alanı.")
    return obj


def _no_constant(_):
    raise Invalid("Geçersiz JSON sayısı.")


def parse_json(raw: bytes, *, data=False):
    options = dict(parse_float=Decimal, parse_int=Decimal) if data else {}
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique,
                          parse_constant=_no_constant, **options)
    except Invalid:
        raise
    except (ValueError, RecursionError, ArithmeticError):
        raise Invalid("Geçersiz UTF-8 JSON.") from None


def _json(stream, digest):
    import ijson
    if stream.read(3) != b"\xef\xbb\xbf":
        stream.seek(0)
    tokens = iter(ijson.basic_parse(stream))
    event, _ = next(tokens)
    wrapped = event == "start_map"
    if wrapped:
        if next(tokens) != ("map_key", "rows"):
            raise Invalid("JSON kökünde yalnızca rows dizisi destekleniyor.")
        event, _ = next(tokens)
    if event != "start_array":
        raise Invalid("JSON nesnelerinden oluşan bir dizi bekleniyor.")

    def records():
        for event, _ in tokens:
            if event == "end_array":
                if wrapped and next(tokens) != ("end_map", None):
                    raise Invalid("JSON kök alanları geçersiz.")
                if next(tokens, None) is not None:
                    raise Invalid("Dizi sonunda fazladan veri var.")
                return
            if event != "start_map":
                raise Invalid("Her satır düz bir JSON nesnesi olmalıdır.")
            row = {}
            for kind, key in tokens:
                if kind == "end_map":
                    break
                if kind != "map_key" or key in row or len(row) >= MAX_COLUMNS:
                    raise Invalid("Tekrarlanan veya geçersiz JSON alanı.")
                tag, value = next(tokens)
                if tag not in ("string", "number", "null"):
                    raise Invalid("JSON hücreleri düz değerler olmalıdır.")
                row[key] = value
            yield row

    it = records()
    first = next(it, None)
    if not first:
        raise Invalid("JSON verisi boş.")

    def values():
        yield tuple(first.values())
        for item in it:
            if item.keys() != first.keys():
                raise Invalid("JSON satırlarının sütunları farklı.")
            yield tuple(item[k] for k in first)
    return table(first, values(), digest)


def _excel(stream, digest):
    try:
        import defusedxml.ElementTree  # noqa: F401
        import openpyxl
    except ImportError:
        raise Invalid("Excel desteği için excel ek paketi gerekiyor.") from None
    with ZipFile(stream) as archive:
        if len(archive.infolist()) > 256 or sum(z.file_size for z in archive.infolist()) > MAX_EXPANDED:
            raise Invalid("Excel dosyası açılmış boyut sınırını aşıyor.")
        if any("vbaproject" in n.lower() or "externallinks/" in n.lower() for n in archive.namelist()):
            raise Invalid("Makrolar ve dış çalışma kitabı bağlantıları desteklenmiyor.")
    stream.seek(0)
    book = openpyxl.load_workbook(stream, read_only=True, data_only=False, keep_links=False)
    try:
        if len(book.sheetnames) != 1:
            raise Invalid("Tek çalışma sayfası içeren bir .xlsx dosyası seçin.")
        sheet = book.worksheets[0]
        if (sheet.max_row or 0) > MAX_ROWS + 1 or (sheet.max_column or 0) > MAX_COLUMNS:
            raise Invalid("Excel satır veya sütun sınırı aşıldı.")
        sheet.reset_dimensions()

        def records():
            for row in sheet.iter_rows():
                if any(c.data_type in {"f", "e"} for c in row):
                    raise Invalid("Excel formülü veya hata hücresi bulundu. Yalnızca değerleri kullanın.")
                yield tuple(c.value for c in row)

        rows = records()
        return table(next(rows, ()), rows, digest)
    finally:
        book.close()


def _parquet(stream, digest):
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        raise Invalid("Parquet desteği için parquet ek paketi gerekiyor.") from None
    with pq.ParquetFile(stream, thrift_string_size_limit=MAX_BYTES,
                        thrift_container_size_limit=100000) as source:
        meta = source.metadata
        if (meta.num_rows > MAX_ROWS or meta.num_columns > MAX_COLUMNS or meta.num_row_groups > 512
                or sum(meta.row_group(i).total_byte_size for i in range(meta.num_row_groups)) > 128 * 1024 * 1024):
            raise Invalid("Parquet boyut sınırı aşıldı.")
        checks = (pa.types.is_integer, pa.types.is_decimal, pa.types.is_string,
                  pa.types.is_large_string, pa.types.is_floating)
        if any(not any(check(f.type) for check in checks) for f in source.schema_arrow):
            raise Invalid("Parquet yalnızca düz metin ve sayısal sütunlar içermelidir.")

        def records():
            for batch in source.iter_batches(batch_size=128, use_threads=False):
                yield from zip(*(column.to_pylist() for column in batch.columns), strict=True)
        return table(source.schema_arrow.names, records(), digest)


@contextmanager
def spool():
    with SpooledTemporaryFile(max_size=256 * 1024, mode="w+b") as stream:
        yield stream


def _csv_lines(wrapper):
    # Limit the parser's allocation even if a bad line has millions of delimiters.
    # A legal one-line record fits even when every character is a doubled quote.
    maximum = MAX_COLUMNS * (2 * MAX_CELL + 3) + 2
    while line := wrapper.readline(maximum + 1):
        if len(line) > maximum:
            raise Invalid("CSV satır uzunluğu sınırı aşıldı.")
        yield line


def read_stream(stream, kind: str, delimiter: str = ",") -> Table:
    stream.seek(0)
    digest = sha256()
    count = 0
    while chunk := stream.read(65536):
        count += len(chunk)
        if count > MAX_BYTES:
            raise Invalid("32 MiB sınırı aşıldı.")
        digest.update(chunk)
    if not count:
        raise Invalid("Dosya boş.")
    stream.seek(0)
    key = digest.hexdigest()
    try:
        if kind == "csv" and delimiter in (",", ";", "\t"):
            wrapper = io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")
            try:
                rows = csv.reader(_csv_lines(wrapper), delimiter=delimiter, strict=True)
                return table(next(rows, ()), rows, key)
            finally:
                wrapper.detach()
        if kind == "json":
            return _json(stream, key)
        if kind == "xlsx":
            return _excel(stream, key)
        if kind == "parquet":
            return _parquet(stream, key)
        raise Invalid("Dosya biçimi veya ayraç desteklenmiyor.")
    except Invalid:
        raise
    except Exception:
        raise Invalid("Dosya okunamadı. Biçim, kodlama ve içeriği kontrol edin.") from None


def read_file(raw: bytes, kind: str, delimiter: str = ",") -> Table:
    return read_stream(io.BytesIO(raw), kind, delimiter)
