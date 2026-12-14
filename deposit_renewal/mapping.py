"""Explicit schema mapping and conditions for one common TRY term."""
from datetime import date
from decimal import Decimal, localcontext
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .engine import MATH, evaluate
from .examples import PROFILE_A, PROFILE_B, PROFILE_B2, example
from .model import Balance, Case, Offer, Profile, Retained, Retention, Scenario, Term
from .tables import Invalid, Table

PROFILES = {"A": PROFILE_A, "B": PROFILE_B, "B2": PROFILE_B2}
FIELDS = ("group", "principal", "offer", "rate", "retention")
STRESSES = ("joint", "severe")
UNITS = Literal["fraction", "percent"]
NUMBERS = {
    "tr": re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]+)?"),
    "en": re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?"),
}
CODE = re.compile(r"[\w][\w .-]{0,47}")


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Mapping(Strict):
    columns: dict[str, str]
    locale: Literal["tr", "en"]
    units: dict[str, UNITS]
    ignored: list[str] = Field(default_factory=list, max_length=32)

    def check(self, source: Table):
        fields = set(self.columns)
        if not set(FIELDS) <= fields <= set(FIELDS + STRESSES):
            raise Invalid("Grup, anapara, teklif, faiz ve baz yenileme zorunludur.")
        if set(self.units) != fields - {"group", "principal", "offer"}:
            raise Invalid("Her oran için yüzde veya ondalık birimi seçin.")
        names = [*self.columns.values(), *self.ignored]
        if len(set(names)) != len(names) or set(names) != set(source.columns):
            raise Invalid("Her sütunu tam bir kez eşleyin veya açıkça hariç tutun.")


class Policy(Strict):
    institution: str
    version: str
    capacity: str
    min_retention: str
    min_rate: str
    max_rate: str
    step: str

    def profile(self):
        return Profile(code(self.institution), code(self.version),
                       *(decimal_text(getattr(self, k)) for k in
                         ("capacity", "min_retention", "min_rate", "max_rate", "step")))


class Stress(Strict):
    funding_rate: str
    available: str
    required: bool


class MarketSelection(Strict):
    dataset: str = Field(pattern="^[a-f0-9]{32}$")
    code: str = Field(max_length=32)
    as_of: str = Field(max_length=40)


class TrialOffer(Strict):
    rate: str
    retained: dict[str,str]


class Worksheet(Strict):
    # Transport-only session proof. Never part of the economic record.
    proof: str = Field(default="",pattern=r"^[a-f0-9]{64}$")
    parent: str = Field(pattern="^[a-f0-9]{64}$")
    principal: str
    offers: list[TrialOffer] = Field(min_length=1,max_length=100)
    capacity: str | None = None
    actor: str = Field(default="local",pattern=r"^[a-zA-Z0-9_./:+-]{1,145}$")


class RequestData(Strict):
    worksheet: Worksheet | None = None
    dataset: str = Field(max_length=64)
    market: MarketSelection | None = None
    mapping: Mapping | None = None
    profile: Literal["A", "B", "B2", "custom"]
    custom: Policy | None = None
    start: str
    end: str
    funding_rate: str
    stresses: dict[str, Stress]
    draw_after_renewal: bool
    rate_locked: bool
    confirmed_try_simple: bool


def iso_date(value: str) -> date:
    try:
        d = date.fromisoformat(value)
        if d.isoformat() == value:
            return d
    except ValueError:
        pass
    raise Invalid("Tarih YYYY-AA-GG biçiminde olmalıdır.")


def code(value) -> str:
    if isinstance(value, Decimal) and value == value.to_integral_value():
        value = format(value, "f").split(".")[0]
    if (not isinstance(value, str) or value.strip() != value or not CODE.fullmatch(value)
            or not value.isprintable()):
        raise Invalid("Geçerli, kısa bir grup veya teklif kodu kullanın.")
    return value


def decimal_text(text: str) -> Decimal:
    if not re.fullmatch(r"[0-9]{1,18}(?:\.[0-9]{1,12})?", text):
        raise Invalid("Koşullar için noktalı ondalık değer bekleniyor.")
    return Decimal(text)


def number(value, locale: str, unit: str | None = None) -> Decimal:
    # Numeric JSON / SQL / Excel / Parquet cells already have a decimal value.
    if isinstance(value, Decimal):
        result = value
    else:
        if not isinstance(value, str):
            raise Invalid("Eksik sayısal değer.")
        text = value.strip()
        if unit == "percent" and text.count("%") == 1 and (text.startswith("%") or text.endswith("%")):
            text = text.strip("%").strip()
        if not NUMBERS[locale].fullmatch(text):
            raise Invalid("Sayı biçimini, ayraçları ve yüzde birimini kontrol edin.")
        text = text.replace(".", "").replace(",", ".") if locale == "tr" else text.replace(",", "")
        result = Decimal(text)
    if result < 0 or result > Decimal("999999999999999999.99"):
        raise Invalid("Sayı izin verilen aralıkta değil.")
    if unit == "percent":
        sign, digits, exp = result.as_tuple()
        result = Decimal((sign, digits, exp - 2))
    if unit and result > 1:
        raise Invalid("Oran 0–1 veya yüzde 0–100 aralığında olmalıdır.")
    scale = 12 if unit else 2
    if result.as_tuple().exponent < -scale:
        # Remove redundant trailing zeros without rounding significant digits.
        result = Decimal(format(result, "f").rstrip("0").rstrip("."))
    if result.as_tuple().exponent < -scale:
        raise Invalid("Ondalık basamak sınırı aşıldı.")
    return result


def _mapped(source: Table, mapping: Mapping):
    mapping.check(source)
    key = mapping.model_dump_json()
    with source.lock:
        if source.cached is None or source.cached[0] != key:
            source.cached = key, _summarize(source, mapping)
        return source.cached[1]


def _summarize(source: Table, mapping: Mapping):
    pos = {key: source.columns.index(name) for key, name in mapping.columns.items()}
    aggregate = source.count > 256
    offers, balances, seen = {}, [], set()
    shares = {k: [] for k in mapping.units if k != "rate"}
    amounts = {k: {} for k in shares}
    last, principal, groups, total = None, None, 0, Decimal(0)
    # SQLite orders groups on disk. Only the current group's pair set is needed.
    for i, row in source.scan(pos["group"]):
        try:
            group, offer = code(row[pos["group"]]), code(row[pos["offer"]])
            values = {}
            for key in ("principal", *mapping.units):
                try:
                    values[key] = number(row[pos[key]], mapping.locale, mapping.units.get(key))
                except Invalid as e:
                    raise Invalid(f"{key} · {e}") from None
            if group != last:
                last, principal = group, values["principal"]
                if not principal:
                    raise Invalid("Anapara pozitif olmalıdır.")
                total += principal
                groups += 1
                seen.clear()
                if not aggregate:
                    balances.append(Balance(group, principal))
            if offer in seen:
                raise Invalid("Tekrarlanan grup ve teklif çifti.")
            seen.add(offer)
            if principal != values["principal"]:
                raise Invalid("Aynı grupta farklı anapara tutarları.")
            if offers.setdefault(offer, values["rate"]) != values["rate"]:
                raise Invalid("Aynı teklif kodunda farklı faizler.")
            if len(offers) > 100:
                raise Invalid("Tek koşuda en çok 100 teklif karşılaştırılabilir.")
            for key in shares:
                if aggregate:
                    acc = amounts[key]
                    acc[offer] = acc.get(offer, 0) + principal * values[key]
                else:
                    shares[key].append(Retention(offer, group, values[key]))
        except Invalid as e:
            raise Invalid(f"Veri satırı {i} · {e}") from None
    if source.count != groups * len(offers):
        raise Invalid("Her grupta aynı teklif kümesi bulunmalıdır.")
    if aggregate:
        balances = [Balance("portfolio", total)]
        inputs = {k: {"totals": tuple(Retained(o, a) for o, a in acc.items())}
                  for k, acc in amounts.items()}
    else:
        inputs = {k: {"assumptions": tuple(rows)} for k, rows in shares.items()}
    return tuple(balances), tuple(Offer(k, v) for k, v in offers.items()), inputs


def number_retained(value, total):
    if not re.fullmatch(r"[0-9]{1,18}(?:\.[0-9]{1,14})?",value) or Decimal(value)>total:
        raise Invalid("Invalid renewal amount")
    return Decimal(value)


def calculate(req: RequestData, source: Table | None, *, metadata=None):
    if not (req.confirmed_try_simple and req.draw_after_renewal and req.rate_locked):
        raise Invalid("TRY, ortak vade, sabit ikame faizi ve çekim koşulları doğrulanmalıdır.")
    if (req.profile == "custom") != (req.custom is not None):
        raise Invalid("Kurum politikası seçimi geçersiz.")
    with localcontext(MATH):
        profile = req.custom.profile() if req.custom else PROFILES[req.profile]
        term = Term(iso_date(req.start), iso_date(req.end))
        if term.days <= 0:
            raise Invalid("Vade sonu valör tarihinden sonra olmalıdır.")
        if req.dataset in ("sample","demo"):
            if source is not None or req.mapping is not None:
                raise Invalid("Örneğe dış veri eşlemesi eklenemez.")
            c = example()
            balances, offers = c.balances, c.offers
            shares = {"retention": {"assumptions": c.base.assumptions},
                      **{s.id: {"assumptions": s.assumptions} for s in c.stresses}}
        else:
            if source is None or req.mapping is None:
                raise Invalid("Veri kümesi ve sütun eşlemesi gereklidir.")
            balances, offers, shares = _mapped(source, req.mapping)
            if metadata is not None:
                metadata["group_count"]=source.count//len(offers)
                metadata["aggregation"]="principal_times_share" if "totals" in shares["retention"] else "detail"
        if set(req.stresses) != set(shares) - {"retention"}:
            raise Invalid("Stres koşulları eşlenen yenileme sütunlarıyla uyuşmuyor.")
        available = None
        if req.worksheet:
            sheet = req.worksheet
            total = decimal_text(sheet.principal)
            if not total or total.as_tuple().exponent < -2:
                raise Invalid("Invalid principal")
            balances = (Balance("portfolio", total),)
            offers = tuple(Offer("s"+str(i+1), decimal_text(q.rate)) for i,q in enumerate(sheet.offers))
            if len({o.rate for o in offers}) != len(offers):
                raise Invalid("Duplicate rates")
            for o,q in zip(offers,sheet.offers):
                if (set(q.retained) != {"base",*req.stresses} or not profile.step or
                    not profile.min_rate <= o.rate <= profile.max_rate or
                    (o.rate-profile.min_rate)%profile.step):
                    raise Invalid("Offer or stress conflicts with institution rules")
            shares = {("retention" if k=="base" else k): {"totals":tuple(
                Retained(o.id,number_retained(q.retained[k],total)) for o,q in zip(offers,sheet.offers))}
                for k in ("base",*req.stresses)}
            if sheet.capacity is not None:
                available=decimal_text(sheet.capacity)
                if available>profile.capacity:
                    raise Invalid("Capacity above institutional limit")
        base = Scenario("base", term, decimal_text(req.funding_rate), True, True, available=available, **shares["retention"])
        stresses = tuple(Scenario(k, term, decimal_text(s.funding_rate), True, True,
                                  available=decimal_text(s.available), **shares[k])
                         for k, s in req.stresses.items())
        required = tuple(k for k, s in req.stresses.items() if s.required)
        try:
            return evaluate(Case(profile, term, balances, offers, base, stresses, required))
        except ValueError:
            raise Invalid("Profil, faiz aralığı, pozitif fiyat adımı ve tutar sınırlarını kontrol edin.") from None


def demo_request():
    c = example()
    return {
        "dataset": "demo", "profile": "A", "start": str(c.renewal_term.start),
        "end": str(c.renewal_term.end), "funding_rate": str(c.base.funding_rate),
        "confirmed_try_simple": True, "rate_locked": True, "draw_after_renewal": True,
        "stresses": {s.id: {"funding_rate": str(s.funding_rate), "available": str(s.available),
                           "required": s.id in c.required} for s in c.stresses},
    }
