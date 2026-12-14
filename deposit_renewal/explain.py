"""Local-only explanations. The engine owns all prices, amounts and rankings."""
from decimal import Decimal, ROUND_DOWN, localcontext

from .engine import CENT, MATH, Decision, money
from .tables import Invalid
from .thresholds import funding_crossover, retention_threshold


QUESTIONS = {
    "premium": "Daha pahalı teklif ne zaman gerekli olur?",
    "choice": "Hangi teklif seçildi?",
    "cross": "İkame faizi hangi düzeyde başabaş olur?",
    "capacity": "Kapasite yeterli mi?",
    "stress": "Baz teklif stresten geçiyor mu?",
    "draft": "Yeni stres taslağı hazırla",
}
ALIASES = {"Yüksek faizli teklif ne zaman gerekir?": "premium",
           "Başabaş noktası nedir?": "cross", "İkame açığı var mı?": "capacity"}
NAMES = {"base": "Baz", "joint": "Birleşik", "severe": "Ağır", "review": "Ek stres"}
VIOLATIONS = {"insufficient_capacity": "ikame açığı", "below_min_retention": "yenileme eşiği",
              "rate_out_of_bounds": "faiz sınırı", "off_grid": "faiz adımı",
              "missing_retention": "eksik yenileme"}
WARNINGS = {
    "assumptions": "Yenileme payları varsayımdır. Sonuç müşteri teklifi değildir.",
    "no_base": "Baz koşullarda uygun teklif yok.",
    "no_common": "Tüm zorunlu koşulları geçen ortak teklif yok.",
    "no_required": "Zorunlu stres seçilmedi. Ortak seçim yalnız baz koşullarına dayanıyor.",
    "no_higher": "Baz seçiminden daha yüksek faizli bir alternatif yok.",
    "unattainable": "Ekonomik eşik uygulanabilir yenileme aralığının dışında.",
    "unfunded": "Açığı olan teklifte tam dönem maliyeti hesaplanamaz.",
    "not_comparable": "İki uygun teklif olmadan sabit paylarla başabaş kıyası yapılamaz.",
    "informational": "Bilgi amaçlı stres ortak seçimi kısıtlamaz.",
    "pending": "Bu bir taslaktır. Henüz yeni bir sonuç hesaplanmadı.",
    "outside": "Başabaş faizi desteklenen %0–%100 aralığının dışında.",
}
RECIPE = "capacity_minus_10pct_v1"


def resolve(question):
    value = question.strip().rstrip("?").casefold()
    for intent, phrase in QUESTIONS.items():
        if value in (intent, phrase.rstrip("?").casefold()):
            return intent
    for phrase, intent in ALIASES.items():
        if value == phrase.rstrip("?").casefold():
            return intent
    raise Invalid("Yalnızca izinli analiz sorularını seçebilirsiniz.")


def tl(value):
    if value and abs(value) < Decimal("0.005"):
        return "0,01 TL’den az"
    return f"{money(value):,.2f}".translate(str.maketrans(",.", ".,")) + " TL"


def pct(value):
    exact = value * 100
    text = f"{exact:.10f}".rstrip("0").rstrip(".")
    prefix = "%" if Decimal(text) == exact else "yaklaşık %"
    return prefix + text.replace(".", ",")


def label(row):
    return f"{row.offer.id} ({pct(row.offer.rate)})"


def state(row):
    return "eligible" if row.eligible else "blocked"


def describe(row):
    if row.eligible:
        return f"{label(row)} uygun. İkame ihtiyacı {tl(row.need)}."
    reasons = ", ".join(VIOLATIONS[v] for v in row.violations)
    return f"{label(row)} elendi ({reasons}). Karşılanamayan tutar {tl(row.uncovered)}."


def propose(s):
    reduced = (s.capacity * Decimal("0.90")).quantize(CENT, rounding=ROUND_DOWN)
    if reduced == s.capacity:
        raise Invalid("Sıfır kapasite daha fazla azaltılamaz.")
    return {"recipe": RECIPE, "from": s.id, "to": "review", "required": True,
            "before": str(s.capacity), "after": str(reduced), "funding_rate": str(s.funding_rate)}


def explain(decision: Decision, question: str, scenario=None, offer=None):
    with localcontext(MATH):
        return _explain(decision, resolve(question), scenario, offer)


def _explain(d, intent, scenario, offer):
    base, common = d.base_choice, d.protected_choice
    views = {s.id: s for s in (d.base, *d.stresses)}
    required = d.case.required
    if scenario is not None and intent not in ("stress", "capacity", "draft"):
        raise Invalid("Bu soru ayrı bir senaryo kabul etmiyor.")
    if offer is not None and intent != "capacity":
        raise Invalid("Teklif yalnızca kapasite sorusunda seçilebilir.")
    if scenario is None:
        scenario = "base"
        if intent in ("draft", "stress") and d.stresses:
            scenario = (required or tuple(s.id for s in d.stresses))[0]
    if scenario not in views or (intent == "stress" and scenario == "base"):
        raise Invalid("İlgili stres bu kararda bulunmuyor.")
    s = views[scenario]
    if offer is not None and offer not in {r.offer.id for r in s.outcomes}:
        raise Invalid("Teklif bu kararda bulunmuyor.")
    ref = d.base.row(base.selected) if base.selected else None
    alt = None
    facts, warnings = [], ["assumptions"]
    status, draft = common.status, None
    target = offer if offer is not None else base.selected

    def add(key, title, text, *claim):
        facts.append(dict(id=key, title=title, text=text, claim=list(claim)))

    def warn(code):
        if code not in warnings:
            warnings.append(code)

    if not ref:
        warn("no_base")
    if not common.selected:
        warn("no_common")
    if not required:
        warn("no_required")
    if intent in ("choice", "premium") or (not ref and intent == "cross"):
        text = (f"{label(ref)} en düşük uygun baz maliyetini verir. "
                f"Dönem maliyeti {tl(ref.period_cost)}." if ref else WARNINGS["no_base"])
        add("base_choice", "Baz seçimi", text, base.status, base.selected)
    if intent in ("choice", "premium", "stress") or (not ref and intent == "cross"):
        if common.selected:
            winner = d.base.row(common.selected)
            text = (f"{label(winner)} zorunlu koşulları karşılıyor. "
                    f"Baz seçimine göre ek maliyet {tl(d.protection_cost)}.")
        else:
            text = WARNINGS["no_common"]
        add("protection", "Ortak seçim", text, common.status, common.selected)

    if ref and intent in ("premium", "cross"):
        higher = [r for r in d.base.outcomes if r.offer.rate > ref.offer.rate]
        if higher:
            # Prefer the actual protected choice, then the cheapest feasible higher rate.
            alt = min(higher, key=lambda r: (r.offer.id != common.selected, not r.eligible,
                                              r.annual_interest or 0, r.offer.rate, r.offer.id))
        else:
            warn("no_higher")
            if intent == "cross":
                status = "no_pair"
                add("crossover", "Başabaş", WARNINGS["no_higher"], status)

    if intent == "capacity" or (intent == "premium" and ref):
        row = s.row(target) if target else None
        if intent == "capacity":
            status = state(row) if row else base.status
        limits = {"capacity": "kapasite", "min_retention": "asgari yenileme"}
        binding = " ve ".join(limits[k] for k in s.binding)
        text = (f"{NAMES[s.id]} için ikame üst sınırı {tl(s.capacity)}. En az {tl(s.min_retained)} "
                f"yenilenmeli ({binding}).")
        if row:
            text += " " + describe(row)
            if row.uncovered:
                warn("unfunded")
        add("capacity", "Kapasite sınırı", text, s.id, target, state(row) if row else base.status)
        if s.id != "base" and s.id not in required:
            warn("informational")

    if alt:
        a, b = ref.offer.id, alt.offer.id
        pair = f"{label(ref)} ve {label(alt)}"
        if not {"off_grid", "rate_out_of_bounds"}.intersection(alt.violations):
            threshold = retention_threshold(d.base, a, b)
            direction = {"at_least": "en az", "at_most": "en çok",
                         "any": "her uygun pay", "never": "hiçbir pay"}[threshold.direction]
            bound = "" if threshold.threshold is None else " " + pct(threshold.threshold)
            text = (f"{pct(d.base.funding_rate)} ikame faizinde {label(alt)} için "
                    f"{label(ref)} maliyetini aşmayan yenileme payı {direction}{bound}.")
            if not threshold.attainable:
                text += " Bu eşik uygulanabilir aralığın dışında."
            add("retention", "Yenileme eşiği", text, threshold.direction,
                "attainable" if threshold.attainable else "unattainable")
            if not threshold.attainable:
                warn("unattainable")
        if alt.eligible:
            cross = funding_crossover(d.base, a, b)
            if cross.kind == "single":
                text = f"{pair} için yenileme payları sabitken maliyetler {pct(cross.funding_rate)} ikame faizinde eşitlenir."
                if not 0 <= cross.funding_rate <= 1:
                    warn("outside")
                else:
                    side = "üstünde" if alt.retained > ref.retained else "altında"
                    text += f" Bu oranın {side} {b}, {a} teklifinden daha az maliyetlidir."
            elif cross.kind == "parallel":
                text = f"{pair} için paylar eşit ve maliyetler farklı. Kesişim yok."
            else:
                text = f"{pair} her ikame faizinde eşit maliyetlidir."
            kind = cross.kind
        else:
            kind = "not_comparable"
            text = describe(alt)
            warn("not_comparable")
            if alt.uncovered:
                warn("unfunded")
        if intent == "cross":
            status = kind
        add("crossover", "İkame başabaşı", text, kind)

    if intent == "stress" or (intent == "premium" and ref):
        for view in (s,) if intent == "stress" else d.stresses:
            role = "required" if view.id in required else "optional"
            if role == "optional":
                warn("informational")
            rows = [view.row(r.offer.id) for r in (ref, alt) if r]
            if any(r.uncovered for r in rows):
                warn("unfunded")
            if intent == "stress":
                status = state(rows[0]) if rows else base.status
            title = NAMES[view.id] + (" · zorunlu" if role == "required" else " · bilgi amaçlı")
            add(view.id, title, " ".join(map(describe, rows)) or WARNINGS["no_base"],
                role, *(state(r) for r in rows))

    if intent == "draft":
        if "review" in views:
            raise Invalid("Bu kararda ek stres zaten var. Başlangıç kararını açın.")
        draft, status, target = propose(s), "pending", None
        warn("pending")
        add("draft", "Yeni zorunlu stres",
            f"{NAMES[s.id]} senaryosunun kullanılabilir ikame kapasitesi %10 azaltılacak. "
            f"İkame faizi {pct(s.funding_rate)} ve yenileme payları korunacak. Mevcut koşullar kalacak.",
            s.id, RECIPE, status)
    if intent == "premium" and ref and common.selected:
        if common.selected != base.selected:
            failed = [NAMES[v.id] for v in d.stresses
                      if v.id in required and not v.row(base.selected).eligible]
            summary = (f"{label(ref)} {' ve '.join(failed)} stresinde eleniyor. "
                       f"Tüm koşulları geçen en düşük baz maliyetli teklif {label(d.base.row(common.selected))}.")
        else:
            summary = "Baz seçimi tüm zorunlu koşulları sağlıyor. Daha pahalı bir teklife gerek yok."
    elif intent == "draft":
        summary = "Ek stresi inceleyin ve yalnızca uygun bulursanız onaylayın."
    elif intent == "stress":
        summary = (f"{label(ref)} bu streste " + ("uygun." if status == "eligible" else "elendi.")
                   if ref else WARNINGS["no_base"])
    elif intent == "capacity":
        summary = ({"eligible": "İncelenen teklif bu senaryonun tüm koşullarını sağlıyor.",
                    "blocked": "İncelenen teklif bu senaryoda en az bir koşulu ihlal ediyor."}.get(status, WARNINGS["no_base"]))
    elif intent == "cross" and ref:
        summary = f"Baz seçim {label(ref)}." + (f" Karşılaştırılan teklif {label(alt)}." if alt else "")
    else:
        summary = (WARNINGS["no_base"] if not ref else WARNINGS["no_common"] if not common.selected
                   else f"Baz seçim {base.selected}, ortak seçim {common.selected}.")
    return {"intent": intent, "scenario": s.id, "offer": target, "alternative": alt.offer.id if alt else None,
            "status": status, "summary": summary, "facts": facts, "draft": draft,
            "warnings": [{"id": code, "text": WARNINGS[code]} for code in warnings]}
