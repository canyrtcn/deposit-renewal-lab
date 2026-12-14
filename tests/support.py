"""Real loopback HTTP fixtures shared by integration, scale and headless tests."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path

from deposit_renewal.runtime import serve
from deposit_renewal.server import create_app

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples"
COLUMNS = "group principal offer rate retention joint severe".split()


def mapping(tr=False):
    names = "Grup Anapara Teklif Faiz Yenileme Birleşik Ağır".split() if tr else COLUMNS
    return dict(columns=dict(zip(COLUMNS, names)), locale="tr" if tr else "en",
                units={k: "percent" if tr else "fraction" for k in COLUMNS[3:]})


class Client:
    def __init__(self, port):
        self.port = port
        self.url = f"http://127.0.0.1:{port}"

    def send(self, path, body=None, *, status=200, headers=None, raw=False):
        defaults = {}
        if isinstance(body, dict):
            body = json.dumps(body).encode()
            defaults["Content-Type"] = "application/json"
        elif body is not None:
            defaults["Content-Type"] = "application/octet-stream"
        conn = HTTPConnection("127.0.0.1", self.port, timeout=100)
        try:
            conn.request("GET" if body is None else "POST", "/api/" + path, body,
                         headers=defaults | (headers or {}))
            res = conn.getresponse()
            data = res.read()
            assert res.status == status, (path, res.status, data[:300])
            return (data, res.headers) if raw else json.loads(data)
        finally:
            conn.close()


@contextmanager
def serving(db, sources=None, configure=None, *, harness=None):
    app = create_app(db, sources, harness=harness)
    if configure:
        configure(app)
    with serve(app) as endpoint:
        yield Client(endpoint.port)
