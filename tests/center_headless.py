"""Throwaway launch and workspace probes, no visible tabs, network or persistent database."""
import argparse
from contextlib import contextmanager
from pathlib import Path
from fastapi import Request, Response

from deposit_renewal.center import Center, control_app
from deposit_renewal.launcher import Controller
from deposit_renewal.runtime import verified_service
from deposit_renewal.server import create_app
from tests.headless import configure as inject
from tests.workspace_headless import run


@contextmanager
def launch(path,configure=None):
    service=Center(Controller(path.parent/"preferences",legacy=path.parent/"missing"))
    app=control_app(service)
    inject(app,"center-check.js")

    @app.middleware("http")
    async def frame(request:Request, call_next):
        if request.url.path=="/viewport":
            w,h=[int(request.query_params[k]) for k in ("w","h")]
            return Response(f'<!doctype html><body style="margin:0"><iframe src="/#{service.secret}" '
                            f'width="{w}" height="{h}" style="border:0;display:block"></iframe>',
                            media_type="text/html")
        return await call_next(request)
    try:
        with verified_service(app) as endpoint:
            yield endpoint
    finally:
        service.close()


def panels(app):
    inject(app,"panels-check.js")


@contextmanager
def entry(path,configure=None):
    app=create_app(path,offline=True)
    inject(app,"entry-check.js")

    @app.middleware("http")
    async def frame(request:Request,call_next):
        if request.url.path=="/viewport":
            w,h=[int(request.query_params[k]) for k in ("w","h")]
            launch="workspace"
            return Response(f'<!doctype html><body style="margin:0"><iframe src="/#launch={launch}&amp;theme=light&amp;lang=en" '
                            f'width="{w}" height="{h}" style="border:0;display:block"></iframe>',
                            media_type="text/html")
        return await call_next(request)
    with verified_service(app) as endpoint:
        yield endpoint


CENTER=(("requested",932,666),("small-frame",916,601),("compact",1040,700),("tall",930,1000),("center",1440,980),("center-mobile",390,844),("research",1366,1000),("research-mobile",390,844),
        ("institution-mobile",390,844))
PANELS=(("overview",1440,970),("data-mobile",390,844),("history",1280,920),
        ("cli",1366,1040),("cli-mobile",390,844))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--keep",type=Path)
    dest=parser.parse_args().keep
    run(dest,CENTER,server=launch)
    run(dest,PANELS,panels)
    run(dest,(("workspace-entry",1440,990),("help-mobile",390,844)),server=entry)
