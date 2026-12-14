"""Point-in-time, single-series market context. Never an input to the pricing engine."""
import calendar
import csv
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, localcontext
from hashlib import sha256
from functools import cached_property
import io
import re
import secrets
import threading
from time import monotonic

from .engine import MATH
from .record import _digest, _scalar
from .tables import Invalid

TR = timezone(timedelta(hours=3))
MAX_FILE = 1_048_576
SERIES_URL = "https://evds3.tcmb.gov.tr/tumSeriler/450501/bie_mt100h"
REPO_URL = ("https://tcmb.gov.tr/wps/wcm/connect/tr/tcmb%2Btr/main%2Bmenu/temel%2Bfaaliyetler/"
            "para%2Bpolitikasi/merkez%2Bbankasi%2Bfaiz%2Boranlari/1%2Bhafta%2Brepo")
CATALOG_VERSION = "TR/1"
NORMALIZATION = "annual_percent_to_fraction/1"
COMPARISON = "offer_ACT365F_to_annual_effective_minus_market_bp/1"
DISCLAIMER = ("Yıllık bileşik piyasa ortalaması farklı vadeleri ve müşteri gruplarını içerir. "
              "Teklif için aynı koşullarda tekrar yatırım varsayılır. Karar maliyeti basit kalır.")


@dataclass(frozen=True)
class Series:
    name: str
    frequency: str
    rate_type: str
    tenor: str
    owner: str
    url: str
    max_age_days: int
    comparable: bool = False
    currency: str = "TRY"
    unit: str = "percent"


CATALOG = {
    "TP.TRYTAS.MT02": Series("3 Aya Kadar Vadeli (TL Tasarruf Mevduatı, Akım, %)",
                            "weekly","compound","(1M,3M]","TCMB",SERIES_URL,14,True),
    "TP.TRY.MT02": Series("3 Aya Kadar Vadeli (TL Mevduat, Akım, %)",
                         "weekly","compound","(1M,3M]","TCMB",SERIES_URL,14,True),
    "TP.APIFON4": Series("TCMB Ağırlıklı Ortalama Fonlama Maliyeti",
                        "daily","simple","funding","TCMB","https://evds3.tcmb.gov.tr/",5),
    # Local identifiers for file-only series, not guessed EVDS codes.
    "TCMB.REPO.1W": Series("Bir Hafta Vadeli Repo İhale Faiz Oranı",
                           "effective","simple","1W","TCMB",REPO_URL,45),
    "BIST.TLREF": Series("Türk Lirası Gecelik Referans Faiz Oranı",
                         "daily","simple","ON","BIST","https://www.borsaistanbul.com/endeksler/tlref",5),
}
FIELDS = ("code","name","currency","frequency","rate_type","unit","observed_on",
          "published_at","revision","value","vintage")
REASONS = {
    "missing":"Kaynak eksik veya veri oturumu sona erdi.",
    "unpublished":"Karar anında yayımlanmış gözlem yok.",
    "unknown_release":"Fiilî yayım bilgisi eksik. Tarihsel kullanım kapalı.",
    "latest_only":"Yalnız son revize veri var. Tarihsel karşılaştırma kapalı.",
    "stale":"Gözlem güncellik sınırını aştı.",
    "context_only":"Bu seri yalnız bağlam içindir. Mevduat teklifiyle baz puan farkı hesaplanmaz.",
    "term_mismatch":"Vade bir aydan uzun ve üç aya kadar olan dilimde değil.",
    "no_offer":"Uygun baz teklifi yok.",
    "active":"Baz teklifin yıllık bileşik eşdeğeri ile piyasa karşılaştırılıyor.",
}


def series(code):
    if code not in CATALOG:
        raise Invalid("Piyasa seri kodu katalogda bulunamadı.")
    return CATALOG[code]


def iso_day(value):
    try:
        day = date.fromisoformat(value)
        if day.isoformat() == value and 2017 <= day.year < 9999:
            return day
    except (TypeError, ValueError):
        pass
    raise Invalid("Piyasa tarihi 2017 veya sonrasında YYYY-AA-GG biçiminde olmalıdır.")


def instant(value):
    if not isinstance(value,str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]{1,6})?)?(Z|[+-][0-9]{2}:[0-5][0-9])",value):
        raise Invalid("Karar ve yayım saatlerinde açık UTC farkı gerekiyor.")
    try:
        dt = datetime.fromisoformat(value).astimezone(TR)
        if 2017 <= dt.year < 9999:
            return dt
    except (ValueError, OverflowError):
        pass
    raise Invalid("Geçersiz piyasa zaman damgası.")


def percent(value, *, file=False):
    text = str(value)
    marked = text.endswith("%")
    if marked and file:
        text = text[:-1]
    if not re.fullmatch(r"[0-9]{1,3}([.,][0-9]{1,10})?", text):
        raise Invalid("Geçersiz yüzde değeri. Binlik ayraç ve boş değer kabul edilmez.")
    p = Decimal(text.replace(",", "."))
    if p > 100 or (file and 0 < p < 1 and not marked):
        raise Invalid("Ölçek belirsiz. 0 ile 1 arasındaki yüzdeyi % işaretiyle belirtin.")
    return p


def annual_effective(rate, days):
    if type(days) is not int or days <= 0 or not isinstance(rate,Decimal) or not 0 <= rate <= 1:
        raise Invalid("Pozitif vade ve yıllık basit ondalık oran gerekli.")
    with localcontext(MATH):
        return (1 + rate * days / 365) ** (Decimal(365) / days) - 1


def _anniversary(start, months):
    year, m = divmod(start.year * 12 + start.month - 1 + months, 12)
    if year > 9999:
        return date.max
    return date(year, m+1, min(start.day, calendar.monthrange(year,m+1)[1]))


@dataclass(frozen=True)
class Point:
    day: date
    release: str
    available: datetime | None
    revision: int | None
    value: Decimal
    raw_id: str

    def normalized(self, code):
        with localcontext(MATH):
            fraction = _scalar(self.value/100)
        observation = dict(code=code, observed_on=self.day.isoformat(), published_at=self.release or None,
                           available_at=self.available.isoformat() if self.available else None,
                           revision=self.revision, fraction=fraction,
                           rule=NORMALIZATION, catalog=CATALOG_VERSION, **asdict(series(code)))
        return {**observation, "normalized_id": _digest(observation)}


@dataclass(frozen=True)
class Archive:
    code: str
    kind: str
    vintage: str
    raw_sha256: str
    acquired_utc: str
    points: tuple[Point,...]
    ledger_sha256: str | None = None
    metadata_sha256: str | None = None

    @cached_property
    def series_digest(self):
        return _digest([p.normalized(self.code)["normalized_id"] for p in self.points])

    def describe(self):
        return dict(code=self.code, kind=self.kind, vintage=self.vintage,
                    raw_sha256=self.raw_sha256, acquired_utc=self.acquired_utc,
                    normalized_sha256=self.series_digest, normalization=NORMALIZATION,
                    ledger_sha256=self.ledger_sha256, metadata_sha256=self.metadata_sha256,
                    catalog=CATALOG_VERSION, **asdict(series(self.code)))

    def select(self, cutoff):
        # Lexicographic order is observation date first, then published revision.
        if self.vintage == "latest_only":
            return None, "latest_only"
        if any(p.day <= cutoff.date() and not p.available for p in self.points):
            return None, "unknown_release"
        for p in reversed(self.points):
            if p.day <= cutoff.date() and p.available and p.available <= cutoff:
                old = (cutoff.date()-p.day).days > series(self.code).max_age_days
                return p, "stale" if old else "active"
        return None, "unpublished"


def parse_csv(raw, code):
    spec = series(code)
    if not raw or len(raw) > MAX_FILE:
        raise Invalid("Piyasa CSV dosyası boş veya 1 MiB sınırını aşıyor.")
    points, vintage = [], None
    try:
        lines = io.StringIO(raw.decode("utf-8-sig"), newline="")
        rows = csv.reader(lines, delimiter=";", strict=True)
        header = next(rows, [])
        if len(header) != len(FIELDS) or set(header) != set(FIELDS):
            raise Invalid("Piyasa CSV başlıkları eksik, fazla veya tekrarlı.")
        for n, cells in enumerate(rows, 1):
            if len(cells) != len(FIELDS) or n > 2000 or any(len(x)>160 for x in cells):
                raise Invalid("Piyasa dosyası satır veya alan sınırını aşıyor.")
            row = dict(zip(header,cells))
            if row["code"] != code or any(row[k] != getattr(spec,k)
                                          for k in ("name","unit","rate_type","frequency","currency")):
                raise Invalid(f"Piyasa satırı {n} · Kod, ad, para, birim, faiz türü veya frekans uyuşmuyor.")
            if not re.fullmatch("[1-9][0-9]{0,5}",row["revision"]) and not (
                    row["vintage"]=="latest_only" and row["revision"]==""):
                raise Invalid("Revizyon pozitif tamsayı olmalı.")
            if row["vintage"] not in ("archive","synthetic","latest_only") or vintage not in (None,row["vintage"]):
                raise Invalid("Yayım geçmişi sınıfı tanımsız veya karışık.")
            vintage = row["vintage"]
            day, release = iso_day(row["observed_on"]), row["published_at"]
            available = None
            if release:
                if len(release) == 10:
                    published_day = iso_day(release)
                    available = datetime.combine(published_day+timedelta(days=1),time.min,TR)
                else:
                    available = instant(release)
                    published_day = available.date()
                    release = available.isoformat()
                if published_day < day and spec.frequency != "effective":
                    raise Invalid("Yayım gözlemden önce olamaz.")
            points.append(Point(day, release, available, int(row["revision"]) if row["revision"] else None,
                                percent(row["value"],file=True), _digest(row)))
    except (UnicodeError,csv.Error):
        raise Invalid("Geçersiz UTF-8 piyasa CSV dosyası.") from None
    if not points:
        raise Invalid("Piyasa gözlemi yok.")
    points.sort(key=lambda p:(p.day,p.revision or 0))
    prev = None
    for p in points:
        if prev and p.day == prev.day:
            if (vintage=="latest_only" or p.revision != prev.revision+1 or not p.available
                    or not prev.available or p.available <= prev.available):
                raise Invalid("Çelişkili, eksik veya tekrarlı revizyon geçmişi.")
        elif p.revision != 1 and vintage != "latest_only":
            raise Invalid("Arşivde ilk sürüm eksik. Yalnız son sürüm için latest_only seçin.")
        prev = p
    return Archive(code,"csv",vintage,sha256(raw).hexdigest(),datetime.now(timezone.utc).isoformat(),tuple(points))


def comparison(archive, code, as_of, decision):
    cutoff = instant(as_of)
    term = decision.case.renewal_term
    if cutoff > datetime.now(TR) or cutoff.date() > term.start:
        raise Invalid("Karar anı şimdi veya valör gününden ileride olamaz.")
    spec = series(code)
    ctx = dict(code=code, as_of=cutoff.isoformat(), status="missing", active=False,
               warning=DISCLAIMER if spec.comparable else REASONS["context_only"])
    if archive:
        if archive.code != code:
            raise Invalid("Piyasa oturumu seçilen seriye ait değil.")
        ctx.update(archive.describe())
        point, status = archive.select(cutoff)
        ctx["status"] = status
        # Never treat a latest-vintage retrieval as historical publication evidence.
        if status=="latest_only" and archive.kind in ("tcmb","evds") and archive.points:
            p=max((x for x in archive.points if x.day<=cutoff.date()), key=lambda x:x.day, default=None)
            if p is not None and instant(archive.acquired_utc)<=cutoff:
                ctx["live_context"]=dict(day=p.day.isoformat(),percent=_scalar(p.value),
                                         acquired=archive.acquired_utc,stale=(cutoff.date()-p.day).days>spec.max_age_days)
        if point:
            ctx.update(point.normalized(code), raw_id=point.raw_id, value_percent=_scalar(point.value),
                       age_days=(cutoff.date()-point.day).days)
            if archive.ledger_sha256:
                ctx["point_origin"] = ("evds" if not any(p.day==point.day and p.revision>point.revision
                                                          for p in archive.points) else "csv_ledger")
                ctx["release_origin"] = "csv_ledger"
        if status == "active":
            if not spec.comparable:
                ctx["status"] = "context_only"
            elif not _anniversary(term.start,1) < term.end <= _anniversary(term.start,3):
                ctx["status"] = "term_mismatch"
            elif not decision.base_choice.selected:
                ctx["status"] = "no_offer"
            else:
                row = decision.base.row(decision.base_choice.selected)
                with localcontext(MATH):
                    effective = annual_effective(row.offer.rate,term.days)
                    bp = (effective - point.value/100)*10000
                    ctx.update(active=True, comparison_rule=COMPARISON, offer=row.offer.id,
                               days=term.days, annual_effective=_scalar(effective), spread_bp=_scalar(bp),
                               effective_display=f"{effective*100:.4f}".replace(".",","),
                               bp_display=f"{bp:+.2f}".replace(".",","))
    ctx["reason"] = REASONS[ctx["status"]]
    return {**ctx, "context_sha256":_digest(ctx)}


def market_fact(ctx):
    label = {"synthetic":"sentetik", "archive":"beyan edilen arşiv",
             "latest_only":"son revize seri"}.get(ctx.get("vintage"),"kaynak yok")
    text = f"{ctx['code']} · {ctx.get('kind','—').upper()} · {label}. {ctx['reason']}"
    if ctx.get("release_origin")=="csv_ledger":
        text += (" Eski sürüm ve yayım bilgisi CSV arşivinden alındı."
                 if ctx.get("point_origin")=="csv_ledger" else " Yayım bilgisi CSV arşivinden alındı.")
    if ctx.get("observed_on"):
        rate_type = "yıllık bileşik" if ctx["rate_type"]=="compound" else "yıllık basit"
        text += (f" Gözlem {ctx['observed_on']}, yayım {ctx['published_at']}, revizyon {ctx['revision']}. "
                 f"Piyasa %{ctx['value_percent'].replace('.',',')} ({rate_type}).")
    if ctx.get("published_at") and len(ctx["published_at"])==10:
        text += " Yayım saati bilinmediğinden izleyen gün esas alındı."
    if ctx["active"]:
        text += (f" {ctx['offer']} için ACT/365F yıllık bileşik eşdeğer %{ctx['effective_display']}. "
                 f"Teklif eksi piyasa {ctx['bp_display']} bp.")
    return (dict(id="market",title="Piyasa bağlamı",text=text,claim=[ctx["context_sha256"],ctx["status"]]),
            dict(id="market_basis",text=ctx["warning"]))


class MarketStore:
    """Short-lived immutable source snapshots, not a cross-user price cache."""
    def __init__(self):
        self.items = {}
        self.lock = threading.Lock()

    def sweep(self):
        with self.lock:
            self.items = {k:v for k,v in self.items.items() if v[1] > monotonic()}

    def put(self, archive):
        self.sweep()
        key = secrets.token_hex(16)
        with self.lock:
            if len(self.items)>=4:
                del self.items[next(iter(self.items))]
            self.items[key]=(archive,monotonic()+900)
        return {"dataset":key,"count":len(archive.points),**archive.describe()}

    def get(self, key):
        with self.lock:
            if key in self.items and self.items[key][1] > monotonic():
                return self.items[key][0]
        return None
