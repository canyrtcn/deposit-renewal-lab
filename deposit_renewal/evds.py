"""Bounded EVDS3 GET transport. No API key or arbitrary endpoint in browser requests."""
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import http.client
import os
import ssl

from .market import Archive, Point, MAX_FILE, percent, series
from .record import _digest
from .tables import Invalid, parse_json

HOST = "evds3.tcmb.gov.tr"
ROOT = "/igmevdsms-dis/"


class AuthorizationError(Invalid):
    """EVDS explicitly refused access. Never expose the response body."""


def _get(path, key):
    with closing(http.client.HTTPSConnection(HOST, timeout=8, context=ssl.create_default_context())) as conn:
        conn.request("GET",ROOT+path,headers={"Key":key,"Accept":"application/json","Accept-Encoding":"identity"})
        with conn.getresponse() as res:
            if res.status in (401,403):
                raise AuthorizationError("EVDS erişim izni reddedildi.")
            if (res.status != 200 or res.headers.get_content_type() != "application/json"
                    or res.getheader("Content-Encoding","identity") != "identity"):
                raise Invalid("EVDS yanıtı kabul edilmedi. Yetki ve hizmet durumunu kontrol edin.")
            raw = res.read(MAX_FILE+1)
            if res.length or not raw or len(raw)>MAX_FILE:
                raise Invalid("EVDS yanıtı eksik veya boyut sınırını aşıyor.")
            return raw


def _items(data):
    if isinstance(data,dict):
        rows = data.get("items")
        if not isinstance(rows,list) or str(data.get("totalCount",len(rows))) != str(len(rows)):
            raise Invalid("EVDS yanıtında eksik gözlem veya sayı uyuşmazlığı.")
        return rows
    if isinstance(data,list):
        return data
    raise Invalid("EVDS yanıtı beklenen biçimde değil.")


def fetch(code, start, end, ledger=None):
    spec = series(code)
    if not code.startswith("TP.") or not 0 <= (end-start).days <= 365:
        raise Invalid("Bu seri veya tarih aralığı EVDS ile desteklenmiyor.")
    if ledger and (ledger.code != code or ledger.kind != "csv" or ledger.vintage=="latest_only"):
        raise Invalid("Yayım arşivi seriyle uyuşmuyor.")
    key = os.environ.get("EVDS_API_KEY","")
    if not key or not key.isascii() or not key.isprintable() or key.strip()!=key:
        raise Invalid("EVDS_API_KEY tanımlı değil veya kullanılamıyor. CSV yolunu kullanın.")
    try:
        meta = _get("serieList/type=json&code="+code,key)
        matches = _items(parse_json(meta))
        if (len(matches)!=1 or matches[0].get("SERIE_CODE")!=code
                or matches[0].get("SERIE_NAME")!=spec.name):
            raise Invalid("EVDS katalog kodu ve seri adı doğrulanamadı.")
        for field, expected in (("UNIT",spec.unit),("CURRENCY",spec.currency),
                                ("RATE_TYPE",spec.rate_type),("FREQUENCY",spec.frequency)):
            if field in matches[0] and matches[0][field] != expected:
                raise Invalid("EVDS seri üst verisi sözleşmeyle uyuşmuyor.")
        raw = _get(f"series={code}&startDate={start:%d-%m-%Y}&endDate={end:%d-%m-%Y}&type=json",key)
        column = code.replace(".","_")
        rows = _items(parse_json(raw,data=True))
        if not 1 <= len(rows) <= 1000:
            raise Invalid("EVDS gözlem sayısı geçersiz.")
        points = {}
        for row in rows:
            if (set(row)-{"Tarih",column,"UNIXTIME","YEARWEEK","YEAR","WEEK"}
                    or column not in row or not row.get("Tarih")):
                raise Invalid("EVDS gözlem şeması hatalı.")
            day = datetime.strptime(row["Tarih"],"%d-%m-%Y").date()
            if day in points or not start <= day <= end:
                raise Invalid("EVDS tarihi tekrarlı veya aralık dışında.")
            points[day] = Point(day,"",None,None,percent(row[column]),_digest(row))
        versions = tuple(points[k] for k in sorted(points))
        vintage = "latest_only"
        if ledger:
            # NEVER use UNIXTIME as a release timestamp or backdate a revised value.
            # Bind exactly one published vintage per date by independent value check.
            expected = {p.day:p for p in ledger.points if start <= p.day <= end}
            if set(expected)!=set(points) or any(expected[k].value!=p.value for k,p in points.items()):
                raise Invalid("EVDS ve CSV tarih veya değerleri mutabık değil.")
            versions = tuple(replace(p,raw_id=points[p.day].raw_id) if p is expected[p.day] else p
                             for p in ledger.points if start <= p.day <= end)
            vintage = ledger.vintage
        return Archive(code,"evds",vintage,sha256(raw).hexdigest(),datetime.now(timezone.utc).isoformat(),
                       versions, ledger.raw_sha256 if ledger else None, sha256(meta).hexdigest())
    except Invalid:
        raise
    except Exception:
        raise Invalid("EVDS bağlantısı veya yanıtı doğrulanamadı. CSV ile devam edebilirsiniz.") from None
