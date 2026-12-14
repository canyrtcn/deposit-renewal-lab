"""Decision-scoped model versions, ephemeral historical observations and signed-off changes."""
import asyncio
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, DecimalException, localcontext
import json
from pathlib import Path
import secrets
import threading
import time
from typing import Literal

from fastapi import Request
from pydantic import Field

from .audit import now
from .calibration import METHOD, STEP, Formula, Window, evaluate_models, history, improves
from .engine import MATH, evaluate
from .mapping import Strict, Policy, decimal_text
from .model import Balance, Offer, Retention
from .providers import Failure, catalog
from .record import _canonical, _digest, _scalar
from .review import restore
from .store import evidence
from .tables import Invalid, parse_json
from .thresholds import funding_crossover

HASH = r"^[0-9a-f]{64}$"
COEF = r"^-?\d{1,4}(\.\d{1,12})?$"
MODEL_TOOLS = {"propose_equation", "calibrate_model", "backtest_model"}
NUMERIC = ("capacity", "min_retention", "min_rate", "max_rate", "step")
EXAMPLE = Path(__file__).resolve().parents[1]/"examples"/"renewals.synthetic.csv"


class Quote(Strict):
    id: str = Field(min_length=1, max_length=48)
    rate: str
    share: str


class Shock(Strict):
    factor: str
    funding: str
    capacity: str
    required: bool


class Spec(Strict):
    family: Literal["manual", "weighted", "logistic"]
    equation: str = Field(min_length=1, max_length=180)
    alpha: str = Field(pattern=COEF)
    beta: str = Field(pattern=COEF)
    offers: list[Quote] = Field(min_length=1, max_length=100)
    policy: Policy
    funding: str
    shocks: dict[str, Shock]
    window: Window


class Ref(Strict):
    preview_id: str = Field(pattern=HASH)
    saved: bool = False


class Edit(Ref):
    revision: int = Field(ge=0)
    spec: Spec
    history_id: str = ""


class Analyze(Ref):
    revision: int = Field(ge=0)
    history_id: str
    family: Literal["auto", "weighted", "logistic"] = "auto"
    window: Window


class Action(Ref):
    action: Literal["approve", "reject", "edit", "compare", "rollback"]
    revision: int = Field(ge=0)
    draft: str = ""
    confirmed: bool = False
    target: int | None = Field(default=None, ge=0)


def initial(d):
    p = d.case.profile
    def share(row):
        if row.share is None:
            raise Failure("incomplete")
        return _scalar(row.share.quantize(STEP))
    return Spec(family="manual", equation="share", alpha="0", beta="1",
        policy=Policy(institution=p.institution,version=p.version,
                      **{k:_scalar(getattr(p,k)) for k in NUMERIC}),
        funding=_scalar(d.base.funding_rate),window=Window(),
        offers=[Quote(id=r.offer.id, rate=_scalar(r.offer.rate), share=share(r)) for r in d.base.outcomes],
        shocks={s.id:Shock(factor="1",funding=_scalar(s.funding_rate),capacity=_scalar(s.capacity),
                           required=s.id in d.case.required) for s in d.stresses})


def project(d, spec):
    """Explicit portfolio-level overrides. Stress coefficients scale original changes."""
    try:
        with localcontext(MATH):
            p = spec.policy.profile()
            original = d.case.profile
            if (p.institution != original.institution or p.version != original.version
                    or p.capacity > original.capacity or p.min_retention < original.min_retention
                    or p.min_rate < original.min_rate or p.max_rate > original.max_rate
                    or not p.step or p.step % original.step or (p.min_rate-original.min_rate)%original.step):
                raise Failure("policy")
            if (set(spec.shocks) != {s.id for s in d.stresses}
                    or [r.id for r in spec.offers] != [r.offer.id for r in d.base.outcomes]):
                raise Failure("scope")
            alpha, beta = D(spec.alpha), D(spec.beta)
            if max(abs(alpha),abs(beta)) > 1000:
                raise Failure("range")
            formula = Formula(spec.equation)
            rates, predicted = [], {}
            for q in spec.offers:
                rate, share = decimal_text(q.rate), decimal_text(q.share)
                if (share>1 or not p.min_rate<=rate<=p.max_rate or (rate-p.min_rate)%p.step):
                    raise Failure("policy")
                rates.append(Offer(q.id,rate))
                predicted[q.id] = formula.predict(rate, share, alpha, beta)
            if len({r.rate for r in rates}) != len(rates):
                raise Failure("duplicate")
            def shares(view=None, factor=D(1)):
                values = []
                for key, y in predicted.items():
                    if view:
                        old, shocked = d.base.row(key).share, view.row(key).share
                        if shocked is None or old is None:
                            raise Failure("incomplete")
                        y = (y + factor*(shocked-old)).quantize(STEP)
                    if not 0<=y<=1:
                        raise Failure("range")
                    values.append(Retention(key,"pool",y))
                return tuple(values)
            base = replace(d.case.base, funding_rate=decimal_text(spec.funding),
                           assumptions=shares(), totals=())
            stresses = []
            for s in d.case.stresses:
                opt = spec.shocks[s.id]
                factor, cap = decimal_text(opt.factor), decimal_text(opt.capacity)
                if factor > 5 or cap>p.capacity or (s.id in d.case.required and not opt.required):
                    raise Failure("policy")
                view = next(v for v in d.stresses if v.id == s.id)
                stresses.append(replace(s, assumptions=shares(view, factor), totals=(),
                    funding_rate=decimal_text(opt.funding), available=cap))
            return evaluate(replace(d.case, profile=p, offers=tuple(rates),
                balances=(Balance("pool",d.base.total),), base=base, stresses=tuple(stresses),
                required=tuple(k for k,v in spec.shocks.items() if v.required)))
    except (Invalid, ValueError, DecimalException, TypeError):
        raise Failure("policy") from None


def portfolio(record,d):
    src=record["source"]
    return dict(total=_scalar(d.base.total), offers=len(d.base.outcomes),
                groups=src.get("group_count",len(d.case.balances)), rows=src.get("row_count"),
                kind=src["kind"], source_sha256=_digest(src), decision_sha256=record["decision"]["decision_sha256"],
                start=str(d.case.renewal_term.start), end=str(d.case.renewal_term.end),
                missing=sum(r.share is None for s in (d.base,*d.stresses) for r in s.outcomes),
                blocked=sum(bool(r.violations) for r in d.base.outcomes))


def market_info(record):
    m=record["source"].get("market") or {}
    result={k:m.get(k) for k in ("code","rate_type","observed_on","published_at","revision",
                                  "as_of","context_sha256","value_percent")}
    if m.get("live_context"):
        result["live_context"]=m["live_context"]
    result.update(status=m.get("status","missing"), active=bool(m.get("active")))
    if result["active"]:
        from .market import annual_effective
        results=record["decision"]["results"]
        row=next(r for r in results["base"]["outcomes"] if r["offer"]["id"]==m["offer"])
        with localcontext(MATH):
            effective=annual_effective(D(row["offer"]["rate"]),m["days"])
            bp=(effective-D(m["value_percent"])/100)*10000
            if bp!=D(m["spread_bp"]):
                raise Failure("integrity")
            result.update(effective=_scalar(effective),bp=_scalar(bp))
    return result


def curves(d):
    base=d.base
    cross=None
    if len(d.base_choice.ranking)>=2:
        a,b=d.base_choice.ranking[:2]
        if d.protected_choice.selected and d.protected_choice.selected!=a:
            b=d.protected_choice.selected
        x=funding_crossover(base,a,b)
        if x.kind=="single" and 0<=x.funding_rate<=1:
            with localcontext(MATH):
                def at(key,f):
                    r=base.row(key)
                    return _scalar((r.retained*r.offer.rate+r.need*f)*d.case.renewal_term.days/365)
                cross=dict(rate=_scalar(x.funding_rate),first=a,second=b,lines=[
                    [_scalar(f),at(a,f),at(b,f)] for f in sorted({D(0),base.funding_rate,x.funding_rate,D(1)})])
    # Keep the decisions' Decimal precision. The UI only scales the bars.
    impact=[]
    scenarios=(base,*d.stresses)
    indexed=[{o.offer.id:o for o in scenario.outcomes} for scenario in scenarios]
    with localcontext(MATH):
        for offer in base.outcomes:
            rows=[lookup[offer.offer.id] for lookup in indexed]
            loss=[_scalar(offer.retained-r.retained)
                  if offer.retained is not None and r.retained is not None else None for r in rows]
            complete=all(r.uncovered is not None for r in rows)
            peak=max(range(len(rows)),key=lambda i:rows[i].uncovered) if complete else None
            impact.append(dict(offer=offer.offer.id, loss=loss,
                               gap=_scalar(rows[peak].uncovered) if complete else None,
                               scenario=scenarios[peak].id if complete else None))
    return dict(cross=cross,days=d.case.renewal_term.days,impact=impact)


def model_view(decision):
    data=asdict(decision)
    del data["case"]
    return json.loads(_canonical(dict(**data,curves=curves(decision))))


class Studio:
    """One working set per local analyst. Read the immutable ledger for durable state."""
    def __init__(self,desk):
        self.desk=desk
        self.records=desk.records
        self.lock=threading.RLock()
        self.loaded=self.pending=None
        with self.records.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS studio_events(
                scope TEXT, seq INTEGER, body TEXT NOT NULL, seal TEXT NOT NULL, PRIMARY KEY(scope,seq))""")
            db.execute("""CREATE TABLE IF NOT EXISTS studio_heads(
                scope TEXT PRIMARY KEY, seq INTEGER, seal TEXT NOT NULL)""")

    def sweep(self):
        with self.lock:
            if self.loaded and self.loaded[2]<time.monotonic():
                self.loaded=self.pending=None
            if self.pending and self.pending[1]<time.monotonic():
                self.pending=None

    def read(self,db,scope):
        seq,seal=0,""
        versions=[]
        recent=[]
        for n,raw,stamp in db.execute("SELECT seq,body,seal FROM studio_events WHERE scope=? ORDER BY seq",(scope,)):
            if n!=seq+1 or stamp!=_digest([scope,n,seal,raw]):
                raise Failure("integrity")
            seq,seal=n,stamp
            event=json.loads(raw)
            if event["action"] in ("approve","rollback"):
                versions.append(event)
            recent.append({k:v for k,v in event.items() if k not in ("spec","details")})
            if len(recent)>30:
                recent.pop(0)
        head=db.execute("SELECT seq,seal FROM studio_heads WHERE scope=?",(scope,)).fetchone()
        if (head or (0,""))!=(seq,seal):
            raise Failure("integrity")
        return versions, recent[::-1], seq, seal

    def append(self,db,scope,action,**payload):
        seq,seal=db.execute("SELECT seq,seal FROM studio_heads WHERE scope=?",(scope,)).fetchone() or (0,"")
        seq+=1
        event=dict(action=action,at=now(),seq=seq,method=METHOD,**payload)
        raw=_canonical(event)
        stamp=_digest([scope,seq,seal,raw])
        db.execute("INSERT INTO studio_events VALUES(?,?,?,?)",(scope,seq,raw,stamp))
        db.execute("INSERT OR REPLACE INTO studio_heads VALUES(?,?,?)",(scope,seq,stamp))
        return stamp

    def scoped(self,record,d):
        if link:=record["source"].get("studio"):
            record=self.records.get(link["root"])
            d=restore(record)
        return record,d

    def dataset(self,scope):
        self.sweep()
        return self.loaded[1] if self.loaded and self.loaded[0]==scope else None

    def private_history(self,record):
        with self.lock:
            scope=record["source"].get("studio",{}).get("root",record["id"])
            hist=self.dataset(scope)
            return bool(hist and hist.metadata["kind"]=="realized")

    def load(self,record,d,raw,kind):
        with self.lock:
            origin=record["id"]
            record,d=self.scoped(record,d)
            scope=record["id"]
            cutoff=min(datetime.now(timezone(timedelta(hours=3))).date(),d.case.renewal_term.start)
            if source_date:=record["source"].get("as_of"):
                cutoff=min(cutoff,datetime.fromisoformat(source_date).date())
            hist=history(raw,cutoff,kind)
            if kind=="realized" and EXAMPLE.exists() and hist.groups==history(EXAMPLE.read_bytes(),datetime.max.date(),"synthetic").groups:
                raise Failure("synthetic")
            with self.records.connection() as db:
                db.execute("BEGIN IMMEDIATE")
                versions,_,_,_=self.read(db,scope)
                if versions and versions[-1]["decision"]!=origin:
                    raise Failure("archived")
                self.append(db,scope,"history",tool="inspect_portfolio",history=hist.metadata["sha256"],
                            model="local",details=hist.metadata,kind=kind)
            self.loaded=(scope,hist,time.monotonic()+1800)
            self.pending=None
            return hist.metadata

    def tool(self,record,d,name,view,amount,model="local",window=None,family="auto",adjustments=None):
        from .copilot import compute
        with self.lock:
            root,_=self.scoped(record,d)
            scope=root["id"]
            if name in MODEL_TOOLS:
                return self.operate(record,d,name,None,model,window,family,adjustments)
            result=compute(d,name,view,amount)
            result.update(record=record["id"],source_sha256=_digest(record["source"]))
            if name in ("inspect_portfolio","generate_report"):
                result["portfolio"]=portfolio(record,d)
            if name in ("analyze_market","generate_report"):
                result["market"]=market_info(record)
            if name=="generate_report":
                link=record["source"].get("studio",{})
                result["report"]=dict(record=record["id"],policy=d.case.profile.version,
                    studio={k:link[k] for k in ("revision","model","method","history","kind","draft") if k in link},
                    method=record["decision"]["method"],required=list(d.case.required),
                    inputs=record["decision"]["input_sha256"],result=record["decision"]["decision_sha256"],
                    scenarios=[dict(id=s.id,capacity=_scalar(s.capacity),eligible=sum(r.eligible for r in s.outcomes),
                                    offers=len(s.outcomes)) for s in (d.base,*d.stresses)])
            with self.records.connection() as db:
                db.execute("BEGIN IMMEDIATE")
                self.append(db,scope,"tool",tool=name,model=model,decision=record["id"],
                            source=result["source_sha256"],scenario=view,capacity=amount,result=_digest(result))
            return result

    def operate(self,record,d,action,req=None,model="local",window=None,family="auto",adjustments=None):
        with self.lock, localcontext(MATH), self.records.connection() as db:
            origin=record["id"]
            record,d=self.scoped(record,d)
            scope=record["id"]
            hist=self.dataset(scope)
            hid=hist.metadata["sha256"] if hist else ""
            db.execute("BEGIN IMMEDIATE")
            versions,events,_,seal=self.read(db,scope)
            rev=len(versions)
            current=Spec.model_validate(versions[-1]["spec"]) if versions else initial(d)
            if req and hasattr(req,"revision") and req.revision!=rev:
                raise Failure("stale")
            if req and hasattr(req,"history_id") and req.history_id!=hid:
                raise Failure("stale")
            if action=="state":
                return dict(root=scope, revision=rev, spec=current.model_dump(), history=hist.metadata if hist else None,
                    versions=[{k:v[k] for k in ("at","revision","decision","family","action","history")} for v in versions],
                    events=events,seal=seal,record=origin,
                    active=versions[-1]["decision"] if versions else scope)
            if versions and versions[-1]["decision"]!=origin:
                raise Failure("archived")
            details=dict(decision=origin,model=model,history=hid,source=_digest(record["source"]),
                         revision=rev,tool=action)
            def verify_preview():
                if not getattr(req,"saved",False) and req:
                    from .copilot import context
                    context(self.desk,req)
            if action in ("approve","reject","edit","compare","rollback"):
                if self.desk.harness.policy.role!="analyst":
                    raise Failure("denied")
                if action=="rollback":
                    if req.target is None or req.target>=rev or not req.confirmed:
                        raise Failure("confirmation")
                    source=versions[req.target-1] if req.target else None
                    spec=Spec.model_validate(source["spec"]) if source else initial(d)
                    target=source["decision"] if source else scope
                    restored=self.records.get(target)
                    restore(restored)
                    details.update(revision=rev+1,decision=target,previous=versions[-1]["decision"],
                                   target=req.target,spec=spec.model_dump(),family=spec.family,
                                   kind=source["kind"] if source else "assumption",
                                   history=source["history"] if source else "",human=True)
                    verify_preview()
                    self.append(db,scope,"rollback",**details)
                    self.pending=None
                    return dict(revision=rev+1,decision=target)
                if not self.pending:
                    raise Failure("stale")
                draft=self.pending[0]
                if (not req.draft or req.draft!=draft["draft"] or draft["root"]!=scope
                        or draft["revision"]!=rev or draft["history"]!=hid or draft["record"]!=origin):
                    raise Failure("stale")
                details.update(draft=req.draft,model=draft["model"],tool=draft["tool"],human=True)
                if action=="compare":
                    self.append(db,scope,action,**details)
                    return dict(before=current.model_dump(),after=draft["spec"],view=model_view(project(d,current)))
                if action in ("reject","edit"):
                    self.append(db,scope,action,**details)
                    self.pending=None
                    return dict(revision=rev,spec=draft["spec"])
                if not req.confirmed or not draft["allowed"]:
                    raise Failure("confirmation")
                spec=Spec.model_validate(draft["spec"])
                new=project(d,spec)
                if _digest(model_view(new))!=draft["result"]:
                    raise Failure("integrity")
                verify_preview()
                base=self.records._insert(db,record,"save")
                link=dict(root=scope,revision=rev+1,draft=req.draft,model=draft["model"],method=METHOD,
                          history=draft["training"],kind=draft["training_kind"],spec=spec.model_dump())
                src={k:v for k,v in base["source"].items() if k not in ("derivation","market","mapping","full_funding_estimates","scenario_actor","parent_id")}
                src.update(studio=link,profile_origin="custom",aggregation="portfolio_model",
                           parent_source_sha256=details["source"])
                new_record=self.records._insert(db,evidence(new,src),"save")
                details.update(revision=rev+1,decision=new_record["id"],previous=versions[-1]["decision"] if rev else scope,
                               spec=spec.model_dump(),family=spec.family,kind=link["kind"],history=link["history"])
                self.append(db,scope,"approve",**details)
                self.pending=None
                return dict(revision=rev+1,decision=new_record["id"])

            analysis=None
            conditions_only=False
            def assess(win, candidate=None):
                cutoff=None
                if hist and current.family!="manual" and versions:
                    # Recover the boundary from a chain-verified upload event, even after rollback.
                    for (raw,) in db.execute("SELECT body FROM studio_events WHERE scope=? ORDER BY seq DESC",(scope,)):
                        event=json.loads(raw)
                        if event["action"]=="history" and event["history"]==versions[-1]["history"]:
                            cutoff=event["details"]["end"]
                            break
                return evaluate_models(hist,win,current,candidate,seen_through=cutoff)
            if action in MODEL_TOOLS and not adjustments:
                win=req.window if req else window or current.window
                chosen=req.family if req else family
                analysis=assess(win)
                if chosen!="auto":
                    option=next((o for o in analysis["candidates"] if o["family"]==chosen),None)
                    if not option:
                        raise Failure("rank")
                    analysis.update(proposed=option,improved=improves(analysis,option))
                best=analysis["proposed"]
                spec=current.model_copy(update={k:best[k] for k in ("family","equation","alpha","beta")} | {"window":win})
            else:
                if adjustments:
                    if action!="propose_equation" or set(adjustments)-{"alpha","beta"}:
                        raise Failure("invalid")
                    expression=current.equation
                    if expression.strip()=="share":
                        expression="alpha + beta * share"
                    if any(key not in expression for key in adjustments):
                        raise Failure("invalid")
                    spec=Spec.model_validate({**current.model_dump(),**adjustments,
                                              "equation":expression,"family":"manual"})
                else:
                    spec=req.spec
                # A fitted equation consumes rate as input. Repricing an existing
                # offer preserves its coefficients and training provenance.
                same_model=all(getattr(spec,k)==getattr(current,k) for k in
                               ("family","equation","alpha","beta","window"))
                if spec.family=="manual":
                    same_model = same_model and spec.offers==current.offers
                else:
                    same_model = same_model and [(o.id,o.share) for o in spec.offers]==[
                        (o.id,o.share) for o in current.offers]
                conditions_only=same_model and spec!=current
                if spec.family!="manual" and not (conditions_only or action=="preview" and same_model):
                    if not hist:
                        raise Failure("nohistory")
                    # Refit on the server, even if the client sends fabricated fitted coefficients.
                    stats=assess(spec.window,spec)
                    for k in ("equation","alpha","beta"):
                        if getattr(spec,k)!=stats["proposed"][k]:
                            raise Failure("stale")
                if action!="preview" and hist and not conditions_only:
                    project(d,spec)
                    analysis=assess(spec.window,spec)
                elif action!="preview" and not conditions_only and versions and versions[-1]["history"]:
                    raise Failure("nohistory")
            candidate=project(d,spec)
            view=model_view(candidate)
            training,kind=hid,hist.metadata["kind"] if hist else "assumption"
            if conditions_only:
                training,kind=(versions[-1]["history"],versions[-1]["kind"]) if versions else ("","assumption")
            simulation_only=bool(not conditions_only and hist and hist.metadata["kind"]=="synthetic" and
                (record["source"]["kind"] not in ("sample","demo") or record["source"].get("profile_origin") or
                 (versions and versions[-1].get("kind")=="realized")))
            data=dict(record=origin,root=scope,revision=rev,history=hid,spec=spec.model_dump(),result=_digest(view),
                      conditions_only=conditions_only,training=training,training_kind=kind,
                      model=model,tool=action,analysis=analysis,simulation_only=simulation_only,
                      allowed=action!="preview" and not simulation_only and (not analysis or analysis["improved"]))
            if action=="preview":
                return dict(**data,view=view)
            verify_preview()
            if action not in ("calibrate_model","backtest_model"):
                data.update(draft=_digest([data,secrets.token_hex(16)]))
                self.pending=(data,time.monotonic()+900)
            stamp=self.append(db,scope,"proposal" if "draft" in data else "tool",**details,
                        family=spec.family,draft=data.get("draft"),spec=data["spec"],result=data["result"],
                        allowed=data["allowed"],details=analysis,conditions_only=conditions_only,training=training,kind=kind)
            return dict(**data,view=view,seal=stamp,source_sha256=details["source"],
                        before=current.model_dump() if adjustments else None)


def attach(app,desk,gateway):
    from .copilot import context
    service=Studio(desk)
    gateway.studio=service

    @app.get("/api/ai/tools")
    def tools():
        return {"tools":catalog()}

    @app.get("/api/studio/example")
    def example():
        return {"csv":EXAMPLE.read_text(encoding="utf8")}

    @app.post("/api/studio/history")
    async def upload(request: Request):
        query=request.query_params
        if query.get("saved") not in ("true","false") or query.get("confirmed")!="true":
            raise Failure("confirmation")
        ref=Ref(preview_id=query.get("preview_id",""),saved=query["saved"]=="true")
        record,d,_=await asyncio.to_thread(context,desk,ref)
        return await asyncio.to_thread(service.load,record,d,await request.body(),query.get("kind"))

    @app.post("/api/studio/{op}")
    async def operation(op: str,request: Request):
        schema={"state":Ref,"preview":Edit,"manual":Edit,"analyze":Analyze,"action":Action}.get(op)
        if not schema:
            raise Failure("invalid")
        req=schema.model_validate(parse_json(await request.body()))
        record,d,_=await asyncio.to_thread(context,desk,req)
        name=req.action if op=="action" else "propose_equation" if op=="analyze" else op
        return await asyncio.to_thread(service.operate,record,d,name,req)

    @app.post("/api/analytics")
    async def charts(request:Request):
        ref=Ref.model_validate(parse_json(await request.body()))
        _,d,_=await asyncio.to_thread(context,desk,ref)
        return curves(d)
