"""Single-process, loopback-only HTTP interface to the deterministic engine."""

import argparse
import asyncio
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict
import json
from pathlib import Path
import secrets
import sqlite3
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from .connectors import load_sources, read_source
from .examples import example
from . import evds, copilot, studio
from .market import CATALOG, MAX_FILE, MarketStore, comparison, iso_day, parse_csv
from .explain import QUESTIONS
from .harness import APPROVED, Harness
from .mapping import PROFILES, Strict, RequestData, calculate, demo_request, iso_date
from .record import _canonical
from .review import Approval, Dismiss, Question, ReviewDesk, StaleReview
from .store import Records, Snapshots, evidence
from .tables import Invalid, MAX_BYTES, parse_json, read_stream, spool

STATIC = Path(__file__).parent / "static"
DEFAULT_DB = Path(__file__).resolve().parents[1] / ".local" / "decisions.sqlite3"


class SourceRead(Strict):
    alias: str
    as_of: str


class Save(Strict):
    request: RequestData
    preview_id: str


class MarketRead(Strict):
    code: str
    start: str
    end: str
    ledger: str | None = None


def error(message, code=422):
    return JSONResponse({"error": message}, status_code=code)


def _evaluate(req, snapshots, desk=None, markets=None, role="analyst"):
    started = time.perf_counter()
    if req.worksheet and not secrets.compare_digest(req.worksheet.proof,snapshots.worksheet_proof(req)):
        raise Invalid("Senaryo kaynağı veya girdileri değişti. Önizlemeyi yeniden oluşturun.")
    if req.dataset in ("sample","demo"):
        source = {"kind": req.dataset, "classification": "synthetic", "version": "1"}
        decision = calculate(req, None)
    else:
        snap = snapshots.get(req.dataset)
        source = {**snap.source}
        decision = calculate(req, snap.table,metadata=source)
        source["mapping"] = req.mapping.model_dump()
    if req.worksheet:
        from .commands import estimates
        source = dict(source,full_funding_estimates=estimates(req.worksheet,req),kind="worksheet",origin_kind=source["kind"],classification="user_supplied",
                      parent_id=req.worksheet.parent, scenario_actor=req.worksheet.actor,
                      input_type="portfolio_override")
    if req.profile == "custom":
        source["profile_origin"] = "custom"
    if req.market:
        selection = req.market
        archive = markets.get(selection.dataset) if markets else None
        source["market"] = comparison(archive,selection.code,selection.as_of,decision)
    data = evidence(decision, source, started=started, role=role)
    return desk.remember(data, decision) if desk else data


def create_app(db_path: Path = DEFAULT_DB, sources_path: Path | None = None, *, drivers=None, harness=None,
               workspace=None, selection=None, offline=False):
    from .workspace import initial, settings, validate_settings, write_json

    selection = selection or {}
    sources = load_sources(sources_path)
    if offline:
        sources = {}
    elif selection.get("source"):
        alias = selection["source"]
        if alias not in sources:
            raise Invalid("Kayıtlı kaynak bulunamadı.")
        sources = {alias: sources[alias]}
    elif workspace:
        sources = {}
    demo = initial(workspace, selection["profile"]) if workspace else demo_request()
    records, snapshots = Records(db_path), Snapshots()
    markets = MarketStore()
    desk = ReviewDesk(records, harness or Harness())
    ingest, computing = asyncio.Lock(), asyncio.Lock()

    async def expire():
        while True:
            await asyncio.sleep(30)
            snapshots.sweep()
            markets.sweep()
            desk.sweep()
            await asyncio.to_thread(app.state.copilot.studio.sweep)

    @asynccontextmanager
    async def lifespan(_):
        task = asyncio.create_task(expire())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            snapshots.sweep(shutdown=True)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    copilot.attach(app, desk, Path(db_path).parent, offline, error)
    studio.attach(app,desk,app.state.copilot)
    def verify_trial(req):
        return _evaluate(req,snapshots,None,markets,desk.harness.policy.role)
    app.state.copilot.verify_trial = verify_trial
    app.state.copilot.worksheet_proof = snapshots.worksheet_proof
    from .market_link import connect
    app.state.copilot.market_link = lambda code,req: connect(markets,code,req)
    drivers = drivers or {}
    assets = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
              "/host.js": ("host.js", "text/javascript"),
              "/audit.js": ("audit.js", "text/javascript"),
              "/review.js": ("review.js", "text/javascript"),
              "/market.js": ("market.js", "text/javascript"),
              "/style.css": ("style.css", "text/css"), "/mark.svg": ("mark.svg", "image/svg+xml")}

    for name in ("assistant.js","workbench.css","desk.css","desk.js","tools-ui.js","workspace.js", "locale.js", "chat.js", "workspace.css", "studio.js", "charts.js", "studio.css","cards.js","bridges.js"):
        assets["/" + name] = (name, "text/css" if name.endswith(".css") else "text/javascript")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        port = request.scope["server"][1]
        host = request.headers.get("host")
        origin = request.headers.get("origin")
        site = request.headers.get("sec-fetch-site")
        sender = getattr(app.state, "control_origin", None)
        ref = request.headers.get("referer")
        # A link from our other loopback port navigates a document. It is
        # same-site, never same-origin. Do not grant fetch, frames or APIs.
        entry = (sender and host == f"127.0.0.1:{port}" and site == "same-site"
                 and request.method == "GET" and request.url.path == "/"
                 and not request.url.query and origin in (None, sender)
                 and ref in (None, sender + "/")
                 and request.headers.get("sec-fetch-mode") == "navigate"
                 and request.headers.get("sec-fetch-dest") == "document")
        callback = request.method == "GET" and request.url.path == copilot.CALLBACK
        if (host not in {f"127.0.0.1:{port}", f"localhost:{port}"} or
                not callback and not entry and (origin not in (None, f"http://{host}") or
                site not in {None, "same-origin", "none"} or
                ref is not None and not ref.startswith(f"http://{host}/"))):
            return error("Yalnız yerel ve aynı kaynaktan erişilebilir.", 403)
        if request.method == "POST":
            is_file = request.url.path in ("/api/sources/file","/api/market/file","/api/studio/history")
            limit = {"/api/market/file":MAX_FILE,"/api/studio/history":2_097_152}.get(
                request.url.path,MAX_BYTES if is_file else 65536)
            size = request.headers.get("content-length", "")
            transfer = request.headers.get("transfer-encoding", "").lower()
            chunked = is_file and request.url.path!="/api/studio/history" and transfer == "chunked" and not size
            if not chunked and (transfer or not size.isdecimal() or len(size) > 8 or int(size) > limit):
                return error("İstek boyut sınırını aşıyor veya uzunluk eksik.", 413)
            expected = "application/octet-stream" if is_file else "application/json"
            if request.headers.get("content-type", "").split(";")[0] != expected:
                return error("Desteklenmeyen istek türü.", 415)
        try:
            response = await call_next(request)
        except Exception:
            # An unhandled exception must not echo input or connection settings.
            return error("İşlem tamamlanamadı. Yerel yapılandırmayı kontrol edin.", 500)
        response.headers.update({
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                                       "base-uri 'none'; form-action 'none'; connect-src 'self'",
        })
        return response

    @app.exception_handler(StaleReview)
    async def stale_review(_, exc):
        return error(str(exc), 409)

    @app.exception_handler(Invalid)
    async def rejected(_, exc):
        return error(str(exc))

    @app.exception_handler(ValidationError)
    async def invalid_body(_, exc):
        return error("İstek şeması geçersiz. Eksik, bilinmeyen veya hatalı türde alan var.")

    @app.exception_handler(sqlite3.Error)
    async def storage_error(_, exc):
        return error("Yerel karar deposuna erişilemedi.", 503)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "method": "single-term-try/1"}

    @app.api_route("/api/appearance",methods=["GET","POST"])
    async def style(request:Request):
        from .workspace import appearance
        if not workspace:
            return {}
        body=parse_json(await request.body()) if request.method=="POST" else None
        return await run_in_threadpool(appearance,workspace,body)

    @app.post("/api/quick")
    async def quick(request:Request):
        from .quick import worksheet
        return worksheet(parse_json(await request.body()))

    @app.get("/license")
    async def license_text():
        return Response((STATIC.parents[1]/"NOTICE").read_bytes()+b"\n"+(STATIC.parents[1]/"LICENSE").read_bytes(),media_type="text/plain")

    @app.get("/api/config")
    def config():
        c = example()
        sample = [{"group": c.balances[0].group, "principal": c.balances[0].principal,
                   "offer": o.id, "rate": o.rate, "retention": c.base.assumptions[i].share,
                   **{s.id: s.assumptions[i].share for s in c.stresses}}
                  for i, o in enumerate(c.offers)]
        return Response(_canonical({
            "sample": sample,
            "market_series": {k:asdict(s) for k,s in CATALOG.items()},
            "questions": QUESTIONS, "provider_enabled": desk.harness.enabled,
            "provider_example": APPROVED if desk.harness.enabled else None,
            "quota": desk.harness.quota(), "review_policy": desk.harness.policy.version,
            "profiles": {k: asdict(p) for k, p in PROFILES.items()}, "initial_request": demo if desk.harness.enabled else dict(demo,dataset="sample"),
            "demo": demo,  # v1 clients and digest-pinned review records
            "offline": offline, "selection": selection,
            "mappings": settings(workspace, "mappings.json") if workspace else None,
            "sources": [{"alias": k, "kind": v["kind"],
                         "enabled": v["kind"] in ("sqlite", "rest") or v["kind"] in drivers}
                        for k, v in sources.items()],
        }), media_type="application/json")

    @app.post("/api/mappings")
    async def append_mapping(request: Request):
        if not workspace:
            return error("Kalıcı çalışma alanı kapalı.", 403)
        item = parse_json(await request.body())
        async with computing:
            values = settings(workspace, "mappings.json") + [item]
            write_json(workspace / "mappings.json", validate_settings("mappings.json", values))
        return {"mappings": values}

    @app.post("/api/sources/file")
    async def file(request: Request):
        query = request.query_params
        if set(query) - {"format", "delimiter"} or len(query.multi_items()) != len(query):
            raise Invalid("Geçersiz dosya parametresi.")
        kind, delimiter = query.get("format"), query.get("delimiter", ",")
        if kind != "csv" and "delimiter" in query:
            raise Invalid("Ayraç yalnızca CSV için tanımlanabilir.")
        async with ingest:
            with spool() as stream:
                async for chunk in request.stream():
                    if stream.tell() + len(chunk) > MAX_BYTES:
                        return error("32 MiB sınırı aşıldı.", 413)
                    await run_in_threadpool(stream.write, chunk)
                data = await run_in_threadpool(read_stream, stream, kind, delimiter)
            return snapshots.put(data, kind, delimiter=delimiter if kind == "csv" else None)

    @app.post("/api/sources/read")
    async def read(request: Request):
        req = SourceRead.model_validate(parse_json(await request.body()))
        if req.alias not in sources:
            raise Invalid("Kaynak tanımlı değil.")
        settings = sources[req.alias]
        async with ingest:
            data = await run_in_threadpool(read_source, settings, iso_date(req.as_of), drivers)
            return snapshots.put(data, settings["kind"], req.alias, req.as_of)

    @app.post("/api/market/file")
    async def market_file(request: Request):
        query = request.query_params
        if set(query) != {"code"} or len(query.multi_items()) != 1:
            raise Invalid("Piyasa dosyası için yalnızca tek seri kodu belirtin.")
        async with ingest:
            buf = bytearray()
            async for chunk in request.stream():
                if len(buf)+len(chunk)>MAX_FILE:
                    return error("Piyasa dosyası 1 MiB sınırını aşıyor.",413)
                buf.extend(chunk)
            archive = await run_in_threadpool(parse_csv,bytes(buf),query["code"])
            return await run_in_threadpool(markets.put,archive)

    @app.post("/api/market/evds")
    async def market_evds(request: Request):
        if offline:
            return error("Örnek modunda dış erişim kapalı.", 403)
        if request.query_params:
            raise Invalid("EVDS isteklerinde URL parametresi kabul edilmez.")
        req = MarketRead.model_validate(parse_json(await request.body()))
        async with ingest:
            archive = markets.get(req.ledger) if req.ledger is not None else None
            if req.ledger is not None and archive is None:
                raise Invalid("Yayım arşivi bulunamadı. CSV dosyasını yeniden okuyun.")
            result = await run_in_threadpool(evds.fetch,req.code,iso_day(req.start),iso_day(req.end),archive)
            return await run_in_threadpool(markets.put,result)

    @app.post("/api/evaluate")
    async def preview(request: Request):
        req = RequestData.model_validate(parse_json(await request.body()))
        async with computing:
            return await run_in_threadpool(_evaluate, req, snapshots, desk, markets, desk.harness.policy.role)

    @app.post("/api/explain")
    async def explain(request: Request):
        req = Question.model_validate(parse_json(await request.body()))
        return await run_in_threadpool(desk.ask, req)

    @app.post("/api/stresses/approve")
    async def approve(request: Request):
        req = Approval.model_validate(parse_json(await request.body()))
        async with computing:
            return await run_in_threadpool(desk.approve, req)

    @app.post("/api/stresses/dismiss")
    async def dismiss(request: Request):
        req = Dismiss.model_validate(parse_json(await request.body()))
        return await run_in_threadpool(desk.dismiss, req)

    @app.post("/api/decisions")
    async def save(request: Request):
        req = Save.model_validate(parse_json(await request.body()))
        async with computing:
            data = await run_in_threadpool(_evaluate, req.request, snapshots, None, markets, desk.harness.policy.role)
        if not req.preview_id.isascii() or not secrets.compare_digest(data["id"], req.preview_id):
            return error("Önizleme değişti. Kaydetmeden önce yeniden hesaplayın.", 409)
        return await run_in_threadpool(records.save, data)

    @app.get("/api/decisions")
    def recent(limit: int = 10, offset: int = 0):
        return records.recent(limit, offset)

    @app.get("/api/decisions/{key}/audit")
    def audit(key: str, limit: int = 10, offset: int = 0):
        try:
            return records.audit(records.get(key), limit, offset)
        except KeyError:
            return error("Karar kaydı bulunamadı.", 404)

    @app.get("/api/decisions/{key}")
    @app.get("/api/decisions/{key}/export")
    def get(key: str, request: Request):
        try:
            data = records.get(key)
        except KeyError:
            return error("Karar kaydı bulunamadı.", 404)
        if request.url.path.endswith("/export"):
            return Response(json.dumps(data, ensure_ascii=False, indent=2), media_type="application/json",
                            headers={"Content-Disposition": f'attachment; filename="decision-{key[:12]}.json"'})
        return data

    @app.get("/{asset:path}")
    def static(asset: str):
        if "/" + asset not in assets:
            return error("Dosya bulunamadı.", 404)
        name, media = assets["/" + asset]
        return Response((STATIC / name).read_bytes(), media_type=media)

    return app


def main():
    from .runtime import serve

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--sources", type=Path)
    args = parser.parse_args()
    try:
        app = create_app(args.db, args.sources)
        with serve(app, port=args.port) as endpoint:
            print(f"Deposit Renewal Lab  {endpoint.url}", flush=True)
            endpoint.wait()
    except KeyboardInterrupt:
        return
    except (Invalid, OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
