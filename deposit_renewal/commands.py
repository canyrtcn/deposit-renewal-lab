"""Compile reversible finance commands. Numeric literals never come from model output."""
from datetime import date,timedelta
from decimal import Decimal as D, localcontext
import re

from .engine import MATH, money
from .mapping import PROFILES, Worksheet, TrialOffer
from .providers import Failure
from .record import _scalar

NUM = r"\d+(?:[.,]\d+)*"
UNIT = r"(?:milyon|million|mn|milyar|billion|bin|thousand|m\b|tl\b|try\b|lira)"
AMT = rf"({NUM})\s*({UNIT})?"
SEP = r"\s*(?:[:=]|olarak|to\b|is\b|of\b|olsun\b)?\s*"
PCT = rf"(?:%\s*)?({NUM})\s*%?"
EXPLICIT_PERCENT = rf"(?:%\s*({NUM})|({NUM})\s*%)"
DATE = r"(\d{4}-\d\d-\d\d|\d{1,2}[./]\d{1,2}[./]\d{4})"
SHOCK = r"\b(birlesik|joint|agir|severe|baz|base)\b"
CODES = {"birlesik":"joint","joint":"joint","agir":"severe","severe":"severe","baz":"base","base":"base"}


def normalize(text):
    return text.casefold().replace("i̇","i").translate(str.maketrans("şıçğüö","sicguo"))


def num(n):
    if len(n)>26:
        raise Failure("amount")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3}){2,}|\d{1,3}(?:,\d{3}){2,}",n):
        n=n.replace(".","").replace(",","")
    try:
        v=D(n.replace(",","."))
    except ArithmeticError:
        raise Failure("amount") from None
    if not v.is_finite() or v<0:
        raise Failure("amount")
    return v


def cash(n, unit, lang="tr"):
    # In a plain currency amount a single grouping separator can change scale 1000x.
    # Never guess with a mismatched locale or a scaled amount like "1.000 million".
    if re.fullmatch(r"\d{1,3}[.,]\d{3}", n):
        separator = "." if lang == "tr" else ","
        if separator not in n or unit not in (None, "tl", "lira", "try"):
            raise Failure("amount")
        n = n.replace(separator, "")
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+[.,]\d{1,2}", n):
        from .mapping import number
        n = format(number(n, lang), "f")

    factor={"milyon":10**6,"mn":10**6,"million":10**6,"m":10**6,
            "milyar":10**9,"billion":10**9,"bin":1000,"thousand":1000}
    v=num(n)*factor.get(unit,1)
    if v>=10**18 or money(v)!=v:
        raise Failure("amount")
    return v


def ratio(n):
    v=num(n)/100
    if v>1 or v.as_tuple().exponent < -12:
        raise Failure("range")
    return v


def day(n):
    if "-" in n:
        return date.fromisoformat(n)
    a,b,c=map(int,re.split(r"[./]",n))
    return date(c,b,a)


def interpret(text,lang="tr"):
    """A bounded vocabulary of explicit amounts, rates, dates and policy choices."""
    s=normalize(text).replace("yuzde ","%")
    s=re.sub(r"\b(\d+)\s*(?:nolu|numarali|numarali olan) teklif",r"teklif \1",s)
    s=re.sub(r"\b(teklif|offer)\s*(\d{1,2})(?:['’](?:yi|yu|i|u|nin|nun)|\s+(?:yi|yu))\s*",r"\1 \2 ",s)
    s=re.sub(r"\b(vadesi dolan|ana para|anapara)\s+(?:para\w*|miktar\w*|bakiye\w*)\b","anapara",s)
    s=re.sub(r"\b(\d+(?:[.,]\d+)?)\s*(milyon|milyar|bin)(?:u|i|unu|ini|luk|lik)?\s+(?:tl |lira )?(?:kalacak|kaldi|kalsin|yenilen\w*)",r"yenilenen \1 \2",s)
    s=re.sub(r"\b(\d+(?:[.,]\d+)?)\s*(milyon|milyar|bin)(?:u|i|unu|ini|luk|lik)?\s+(?:tl |lira )?(?:cikti|cikacak|cekildi)",r"ikame fon \1 \2",s)
    fields={}
    spans=[]
    if re.search(r"(?:^|\s)[−-]\s*%?\s*\d",s):
        raise Failure("amount")
    def put(name,v,m):
        if name in fields and fields[name]!=v:
            raise Failure("ambiguous")
        fields[name]=v
        spans.append(m.span())
    def vacant(m):
        return not any(a<m.end() and b>m.start() for a,b in spans)
    def matches(pattern):
        for m in re.finditer(pattern,s):
            if vacant(m):
                yield m
    def scope(pos):
        words=list(re.finditer(SHOCK+r"(?! puan)",s[:pos]))
        return CODES[words[-1][1]] if words else "base"

    # Parse increments before absolute values. Never read a change of 25 bp as 25%.
    relative=r"(ikame faiz\w*|fonlama faiz\w*|funding rate|kapasite\w*|capacity|teklifler\w*|offers)"
    relative+=r"\s+(?:by )?("+NUM+r")\s*(baz puan|bp|bps|puan|milyon|million|tl|try)\s*(art[i]?r\w*|yukselt\w*|azalt\w*|dusur\w*|indir\w*|up|down)"
    for m in matches(relative):
        sign=-1 if m[4].startswith(("azalt","dusur","indir","down")) else 1
        cap=m[1].startswith(("kapasite","capacity"))
        if cap!=(m[3] in ("milyon","million","tl","try")):
            raise Failure("ambiguous")
        if cap:
            put(scope(m.start())+".capacity_delta",sign*cash(m[2],m[3],lang),m)
        else:
            delta=num(m[2])*sign/(100 if m[3]=="puan" else 10000)
            put("offers_delta" if m[1].startswith(("teklif","offers")) else scope(m.start())+".funding_delta",delta,m)
    for m in re.finditer(r"\b(?:art[i]?r\w*|yukselt\w*|azalt\w*|dusur\w*|increase|decrease|raise|reduce)\b",s):
        if vacant(m) and re.search(r"\d",s):
            raise Failure("ambiguous")
    # A standalone basis point quote is not a percentage. Require an explicit direction.
    for m in matches(r"\b(?:baz puan\w*|bps?|basis points?|puan)\b"):
        if re.search(r"\d",s):
            raise Failure("ambiguous")
    for key,pattern in [("start","valor(?: tarihi)?|value date|start date"),
                        ("end","vade(?: (?:sonu|bitisi))?|maturity(?: date)?|end date")]:
        for m in matches("(?:"+pattern+")"+SEP+DATE):
            put(key,day(m[1]),m)
    for m in matches(r"(\d+)\s*(?:gun|days?)"):
        put("days",int(m[1]),m)
    for m in matches(r"\b(?:kurum|institution|profil|profile)(?:u|unu|i)?"+SEP+r"(b2|a|b)\b"):
        put("profile",m[1].upper(),m)
    for m in matches(r"\b(a|b2|b)\s+(?:kurumu|profili|profile|institution)"):
        put("profile",m[1].upper(),m)
    if "profile" not in fields and re.search(r"\b(?:kurum|profil|profile|institution)\s+[a-z]\d?\b", s):
        raise Failure("policy")
    for k, pattern in [
        ("total",r"ana\s*para\w*|vadesi dolan (?:tutar\w*|mevduat\w*)|principal|maturing (?:amount|balance)"),
        ("renewed",r"yenil(?:enen|inen|enecek|endi)\s*(?:miktar\w*|tutar\w*|mevduat\w*)?|renewed(?: amount)?"),
        ("replacement",r"ikame (?:fon\w*|ihtiyac\w*|tutar\w*)(?!\s*(?:faiz|maliyet))|replacement (?:amount|funding)(?!\s*rate)"),
        ("capacity",r"(?:ikame |fonlama )?kapasite\w*|capacity")]:
        for m in matches("(?:"+pattern+")"+SEP+AMT):
            put(scope(m.start())+".capacity" if k=="capacity" else k,cash(m[1],m[2],lang),m)
        for m in matches(r"(?<![%\d])"+AMT+r"\s*(?:tl |lira |try )?(?:"+pattern+r")\b"):
            if m[2] and not re.search(r"(?:milyon|million|mn|tl|lira),?\s*$",s[:m.start()]):
                put(scope(m.start())+".capacity" if k=="capacity" else k,cash(m[1],m[2],lang),m)
    for m in matches(r"(?:(?:ikame|fonlama) (?:fon )?(?:faiz\w*|maliyet\w*|oran\w*)|(?:funding|replacement)(?: funding)? rate)"+SEP+PCT):
        put(scope(m.start())+".funding",ratio(m[1]),m)
    for m in matches(r"%\s*("+NUM+r")\s*(?:ikame (?:faiz\w*|maliyet\w*)|funding rate)"):
        put(scope(m.start())+".funding",ratio(m[1]),m)
    # An explicit percent names a rate. A bare number after 'offer' names a slot.
    for m in matches(r"(?:teklif|offer)\s*"+EXPLICIT_PERCENT+r"\s*(?:to|yerine|=>|->)\s*"+PCT):
        put("replace",(ratio(m[1] or m[2]),ratio(m[3])),m)
    for m in matches(r"(?:s|teklif\s*|offer\s*)(100|[1-9]\d?)\b\s*(?:yenileme\w*|retention|renewal)"+SEP+PCT):
        put(scope(m.start())+".share_"+m[1],ratio(m[2]),m)
    for m in matches(r"(?:s|teklif\s*|offer\s*)(100|[1-9]\d?)\b\s*(?:faiz\w*|oran\w*|rate)?"+SEP+PCT):
        put("quote."+m[1],ratio(m[2]),m)
    # A withdrawal share is the complement of retention, never an offer.
    exit_word=r"(?:cikis\w*|cikti\w*|cikacak\w*|cekild\w*|ayrildi\w*|exit(?: share)?|withdrawal(?: share)?|withdrawn|outflow)"
    for m in matches(exit_word+r"(?: orani\w*)?"+SEP+PCT):
        put(scope(m.start())+".share",D(1)-ratio(m[1]),m)
    for m in matches(r"(?:%\s*("+NUM+r")|("+NUM+r")\s*%)(?:['’]?[a-z]*)?\s*"+exit_word):
        put(scope(m.start())+".share",D(1)-ratio(m[1] or m[2]),m)
    for m in matches(r"(?:yenileme(?: (?:orani\w*|payi\w*))?|retention|renewal(?: (?:rate|share))?)"+SEP+PCT):
        put(scope(m.start())+".share",ratio(m[1]),m)
    for m in matches(EXPLICIT_PERCENT+r"(?:['’][a-z]*)?\s*(?:yenile\w*|renew\w*|retention)"):
        put(scope(m.start())+".share",ratio(m[1] or m[2]),m)
    for m in matches(r"(?:katsayi\w*|factor|multiplier)"+SEP+"("+NUM+")"):
        put(scope(m.start())+".factor",num(m[1]),m)
    for m in matches(r"(?:zorunlu|mandatory|required|bilgi amacli|optional|informational)"):
        k=scope(m.start())
        if k!="base":
            put(k+".required",m[0] in ("zorunlu","mandatory","required"),m)
    for m in matches(r"(?:birlesik|joint|agir|severe)(?:\s+(?:stres\w*|stress))?"+SEP+EXPLICIT_PERCENT):
        put(scope(m.end())+".share",ratio(m[1] or m[2]),m)

    for m in matches(r"%\s*("+NUM+r")\s*(?:lik |.lik )?teklif\w*\s*(?:yerine |to )?%\s*("+NUM+r")\s*(?:yap|olsun|degistir|ile degistir)"):
        put("replace",(ratio(m[1]),ratio(m[2])),m)
    for m in matches(r"(?:teklif|offer)\s*(?:%\s*)?("+NUM+r")\s*(?:to|yerine|=>|->)\s*%?("+NUM+")"):
        put("replace",(ratio(m[1]),ratio(m[2])),m)
    rates=[]
    if re.search(r"teklif|mevduat faiz|offers?|deposit rate|fiyat|\d\s*[/,]\s*%",s):
        for m in matches(EXPLICIT_PERCENT):
            rates.append(ratio(m[1] or m[2]))
            spans.append(m.span())
        if not rates:
            for m in matches(r"(?:teklif(?:ler|leri| faizi)?|offers?|mevduat faiz\w*|deposit rate)"+SEP+r"(\d+(?:[.,]\d+)?(?:\s*(?:/|ve |and )\s*\d+(?:[.,]\d+)?)*)"):
                rates.extend(ratio(x) for x in re.findall(NUM,m[1]))
                spans.append(m.span())
        if rates:
            fields["rates"]=rates

    if not fields:
        return None
    # Ordinary capacity questions keep their existing read-only stress result.
    if all(k.endswith(".capacity") for k in fields) and len(fields)==1 and not re.search(
            r"yap|ayarla|degistir|guncelle|olsun|uygula|set|change|update|apply|dashboard|ekran",s):
        return None
    if re.search(r"\b(?:yapma|degistirme|istemiyorum|don't|do not|never|iptal)\b",s):
        raise Failure("ambiguous")
    if any(vacant(m) for m in re.finditer(r"\d+",s)):
        raise Failure("ambiguous")
    return fields


def trial(req,d,fields,record,actor):
    from .mapping import iso_date
    out=req.model_copy(deep=True)
    # The engine canonicalizes string IDs, so s10 precedes s2. Worksheet commands
    # must still address the original slot, including its own stress deltas.
    rows=d.base.outcomes
    if req.worksheet:
        rows=tuple(d.base.row(f"s{i+1}") for i in range(len(rows)))
    start=fields.get("start",iso_date(req.start))
    length=fields.get("days",d.case.renewal_term.days)
    if not 1<=length<=3650:
        raise Failure("range")
    end=fields.get("end",start+timedelta(days=length))
    if ("days" in fields and (end-start).days!=length) or not 1<=(end-start).days<=3650:
        raise Failure("range")
    out.start,out.end=str(start),str(end)
    if "profile" in fields:
        out.profile,out.custom=fields["profile"],None
    policy=out.custom.profile() if out.custom else PROFILES[out.profile]
    fields=fields.copy()
    for k,delta in list(fields.items()):
        if not k.endswith("_delta"):
            continue
        field=k.removesuffix("_delta")
        if field=="offers":
            if any(name in fields for name in ("rates","replace")) or any(name.startswith("quote.") for name in fields):
                raise Failure("ambiguous")
            fields["rates"]=[row.offer.rate+delta for row in rows]
            continue
        name,kind=field.split(".")
        prior=next((v for v in (d.base,*d.stresses) if v.id==name),None)
        if not prior or field in fields or "profile" in fields:
            raise Failure("ambiguous")
        value=(prior.capacity if kind=="capacity" else prior.funding_rate)+delta
        if value<0 or (kind=="funding" and value>1):
            raise Failure("range")
        fields[field]=value
    funding=fields.get("base.funding",d.base.funding_rate)
    out.funding_rate=_scalar(funding)
    if "total" in fields and fields["total"]>=10**18:
        raise Failure("amount")
    total=fields.get("total",d.base.total)
    if not total:
        raise Failure("amount")
    renewed=fields.get("renewed")
    if "replacement" in fields:
        implied=total-fields["replacement"]
        if renewed is not None and renewed!=implied:
            raise Failure("balance")
        renewed=implied
    if "base.share" in fields:
        implied=fields["base.share"]*total
        if renewed is not None and renewed!=implied:
            raise Failure("balance")
        renewed=implied
    if renewed is not None and not 0<=renewed<=total:
        raise Failure("balance")
    rates=fields.get("rates",[r.offer.rate for r in rows])
    if "replace" in fields:
        old_rate,new_rate=fields["replace"]
        if rates.count(old_rate)!=1 or "rates" in fields or any(k.startswith("quote.") for k in fields):
            raise Failure("ambiguous")
        rates[rates.index(old_rate)]=new_rate
    by_rate={x.offer.rate:x for x in rows}
    listed="rates" in fields and "offers_delta" not in fields
    if listed and len(by_rate)!=len(rows):
        raise Failure("ambiguous")
    if listed and renewed is None and any(r not in by_rate for r in rates):
        if not all(f"base.share_{i+1}" in fields for i in range(len(rates))):
            raise Failure("shares")
    if len(rates)>100:
        raise Failure("range")
    for k,v in fields.items():
        if k.startswith("quote."):
            i=int(k.split(".")[1])-1
            if i>=len(rates) or "rates" in fields:
                raise Failure("ambiguous")
            rates[i]=v
    for key in fields:
        if ".share_" in key:
            name,n=key.split(".share_")
            if int(n)>len(rates) or name+".share" in fields or name+".factor" in fields or (name=="base" and renewed is not None):
                raise Failure("ambiguous")
    cap=fields.get("base.capacity",None if "profile" in fields else d.case.base.available)
    if cap is not None and cap>policy.capacity:
        raise Failure("capacity")
    for k in fields:
        if "." in k and k.split(".")[0] not in ("quote","base",*out.stresses):
            raise Failure("scenario")
    if "base.factor" in fields:
        raise Failure("scenario")
    for key,stress in out.stresses.items():
        if key+".capacity" in fields:
            if fields[key+".capacity"]>policy.capacity:
                raise Failure("capacity")
            stress.available=_scalar(fields[key+".capacity"])
        if key+".funding" in fields:
            stress.funding_rate=_scalar(fields[key+".funding"])
        if key+".required" in fields:
            if stress.required and not fields[key+".required"]:
                raise Failure("policy")
            stress.required=fields[key+".required"]
    offers=[]
    for i,rate in enumerate(rates):
        if not policy.min_rate<=rate<=policy.max_rate or (rate-policy.min_rate)%policy.step:
            raise Failure("policy")
        old=rows[min(i,len(rows)-1)]
        if listed:
            old=by_rate.get(rate,old)
        if old.share is None:
            raise Failure("incomplete")
        remain=renewed if renewed is not None else total*old.share
        if f"base.share_{i+1}" in fields:
            remain=fields[f"base.share_{i+1}"]*total
        values={"base":_scalar(remain.quantize(D("1e-14")))}
        for stress in d.stresses:
            key=stress.id
            factor=fields.get(key+".factor",D(1))
            if factor>5 or (key+".share" in fields and key+".factor" in fields):
                raise Failure("range")
            before=stress.row(old.offer.id).share
            if before is None:
                raise Failure("incomplete")
            amount=(fields[key+".share"]*total if key+".share" in fields else
                    remain+total*(before-old.share)*factor)
            if f"{key}.share_{i+1}" in fields:
                amount=fields[f"{key}.share_{i+1}"]*total
            if not 0<=amount<=total:
                raise Failure("range")
            values[key]=_scalar(amount.quantize(D("1e-14")))
        offers.append(TrialOffer(rate=_scalar(rate),retained=values))
    if len(set(rates))!=len(rates):
        raise Failure("duplicate")
    out.worksheet=Worksheet(parent=record["id"],principal=_scalar(total),offers=offers,
                            capacity=_scalar(cap) if cap is not None else None,actor=actor)
    return out


def estimates(worksheet, req):
    """Separate reference only. Never substitute these for an unfunded outcome."""
    days=(date.fromisoformat(req.end)-date.fromisoformat(req.start)).days
    with localcontext(MATH):
        rows=[]
        for q in worksheet.offers:
            r=D(q.retained["base"])
            need=D(worksheet.principal)-r
            cost=money((r*D(q.rate)+need*D(req.funding_rate))*days/365)
            rows.append(dict(rate=q.rate,retained=_scalar(r),need=_scalar(need),cost=str(cost),
                             annual_rate=_scalar((r*D(q.rate)+need*D(req.funding_rate))/D(worksheet.principal)),
                             funding_cost=str(money(need*D(req.funding_rate)*days/365)),
                             renewal_cost=str(money(r*D(q.rate)*days/365))))
        return rows


# Surface navigation is declarative. The client maps these IDs to existing controls.
VIEWS = {
    "studio":r"model atolye|model studio|denklem editor",
    "reports":r"raporlar|reports|power ?bi",
    "connect":r"veri bagla|connect data|csv yukle|dosya yukle",
    "methods":r"metodoloji|methodology",
    "openQuick":r"hizli hesap|quick calc",
    "history":r"kayitlar|gecmis karar|decision history",
    "prefs":r"ayarlar|settings",
    "aiSettings":r"ai baglanti|ai connection",
    "howOpen":r"nasil kullan|how to use",
    "marketOpen":r"piyasa ayar|market settings",
    "cost":r"maliyet egrisi|cost curve",
    "cross":r"basabas grafig|break.even chart",
    "heat":r"stres harita|stress map",
    "cap":r"kapasite gosterg|capacity chart",
    "gap":r"en yuksek acik|peak gap",
    "loss":r"yenileme kaybi|retention loss",
    "light":r"acik tema|light mode|light theme",
    "dark":r"koyu tema|dark mode|dark theme",
    "tr":r"turkce|turkish",
    "en":r"ingilizce|english",
    "learn":r"ogrenme mod|learning mode",
    "undo":r"geri al|onceki senaryoya don|undo",
}


def parse_action(text,lang="tr"):
    s=normalize(text).replace("’","'")
    if re.search(r"\b(?:istemiyorum|yapma|degistirme|indirme|baglama|ekleme|kaldirma|silme|iptal|"
                 r"art[i]?rma|yukseltme|dusurme|azaltma|guncelleme|uygulama|ayarlama|acma|"
                 r"do not|never|don't|cancel|not change)\b",s):
        raise Failure("no_change")
    if re.search(r"\b(?:zorunlu|bilgi amacli|optional|mandatory|required)\b",s) and re.search(
            r"\b(?:mi|mu|mid[i]r|mudur|is|are|nedir|hangi|which|what)\b",s):
        return None
    if re.search(r"\b(?:nasil|how|explain|anlat|nedir|what is)\b",s) and re.search("tcmb|evds|piyasa|market|repo",s):
        return None
    for k,pattern in VIEWS.items():
        if re.search(pattern,s) and not re.search("nedir|what is|ne demek",s):
            return "workspace_action", k
    if re.search(r"\b(?:doviz|usd|eur|kur(?:u|lari)?|exchange rate)\b",s) and re.search(
            r"\b(?:tcmb|evds|piyasa|market)\b",s) and not re.search(r"\b(?:serisi\w*|seriyi|series|repo|politika|mevduat|aofm|tp\.)",s):
        raise Failure("series")
    if re.search(r"piyasa|market|evds|tcmb|\brepo\b|tp\.",s) and re.search(
            r"\b(?:indir|bagla|yukle|getir|fetch|connect|download|install|guncelle|refresh|cek|import|kur)\b",s):
        if re.search(r"\b(?:doviz|usd|eur|kuru|kurlari|exchange rate)\b", s):
            raise Failure("series")
        if re.search(r"\b(?:mi|mu|nedir|anlat|does|what|why)\b",s):
            return None
        if "://" in s or "@" in s:
            raise Failure("sensitive")
        from .market import CATALOG
        codes=re.findall(r"\btp\.[a-z0-9.]+",s)
        code=codes[0].rstrip(".").upper() if codes else (
            "TCMB.REPO.1W" if re.search("repo|politika|policy",s) else
            "TP.APIFON4" if "aofm" in s else "TP.TRYTAS.MT02")
        if code not in CATALOG or len(codes)>1 or "tlref" in s:
            raise Failure("series")
        if "ornek" in s or "sample" in s:
            if code!="TP.TRYTAS.MT02":
                raise Failure("series")
            code="sample"
        return "fetch_market",code
    if re.search("alpha|alfa|beta|sabit|equation|denklem|backtest|kalibr|kalibre",s):
        return None
    with localcontext(MATH):
        values=interpret(text,lang)
    if values:
        return "preview_scenario",values
    if re.search(r"goster|gec\b|switch|show",s) and (m:=re.search(SHOCK,s)):
        return "workspace_action",CODES[m[1]]
    if re.search(r"yap\b|ayarla|degistir|guncelle|\bset\b|modify|change",s) and re.search(r"\d",s):
        raise Failure("ambiguous")
    return None


def action_scenario(action):
    # A single stress has its own tool contract. Mixed edits reprice the whole book.
    if action[0] != "preview_scenario":
        return "base"
    scopes = {k.split(".")[0] for k in action[1]}
    return next(iter(scopes)) if scopes in ({"joint"},{"severe"}) else "base"


def prepare(gateway,q,record,d,action,actor):
    tool,data=action
    if tool=="workspace_action":
        return dict(tool=tool,view=data)
    if q.workspace is None or gateway.verify_trial(q.workspace)["id"]!=record["id"]:
        raise Failure("stale")
    if tool=="fetch_market":
        if gateway.offline and data!="sample":
            raise Failure("offline")
        req=q.workspace.model_copy(deep=True)
        req.market=gateway.market_link(data,req)
        view="base"
    else:
        with localcontext(MATH):
            req=trial(q.workspace,d,data,record,actor)
        req.worksheet.proof=gateway.worksheet_proof(req)
        view=action_scenario(action)
    verified=gateway.verify_trial(req)
    return dict(tool=tool,view=view,request=req.model_dump(exclude_none=True),
                preview=verified["id"],fields=sorted(data) if tool=="preview_scenario" else [])
