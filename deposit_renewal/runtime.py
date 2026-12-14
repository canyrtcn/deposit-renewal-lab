"""Own one loopback listener. The caller chooses the UI and storage lifetime."""
from contextlib import contextmanager
from dataclasses import dataclass
from http.client import HTTPConnection
import hashlib
import json
import secrets
import socket
import threading
import time
from urllib.parse import urlsplit
import webbrowser

import uvicorn


def same_window(url, origin):
    """A WebView must enforce this on every navigation and deny popups/bridges."""
    parsed = urlsplit(url)
    return (parsed.scheme == "http" and "http://" + parsed.netloc == origin
            and "\\" not in url and not any(ord(c) < 32 for c in url))


def open_view(endpoint, embedded=None, *, fragment=""):
    origin = endpoint.url
    url = origin + ("/#" + fragment if fragment else "")
    if embedded is not None:
        return embedded(url, allow=lambda url: same_window(url, origin),
                        popups=False, privileged_bridge=False)
    return webbrowser.open_new_tab(url)


@contextmanager
def verified_service(app, port=0):
    """Bind first, authenticate a single health response before showing any URL."""
    from fastapi import Request
    nonce = secrets.token_hex(32)
    proof = hashlib.sha256(nonce.encode()).hexdigest()

    @app.middleware("http")
    async def prove(request: Request, call_next):
        nonlocal nonce
        res = await call_next(request)
        if request.url.path == "/api/health" and nonce and res.status_code == 200:
            supplied = request.headers.get("x-launch", "")
            if supplied.isascii() and secrets.compare_digest(supplied, proof):
                res.headers["x-proof"], nonce = nonce, None
        return res

    with serve(app, port=port) as endpoint:
        conn = HTTPConnection("127.0.0.1", endpoint.port, timeout=4)
        try:
            conn.request("GET", "/api/health", headers={"x-launch":proof})
            response = conn.getresponse()
            token = response.getheader("x-proof", "")
            if (response.status != 200 or hashlib.sha256(token.encode()).hexdigest() != proof
                    or json.loads(response.read(4096)).get("status") != "ok"):
                raise RuntimeError("Yerel hizmet doğrulanamadı.")
        finally:
            conn.close()
        yield endpoint


@dataclass(frozen=True)
class Endpoint:
    port: int
    _thread: threading.Thread

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def wait(self):
        while self._thread.is_alive():
            self._thread.join(.25)


@contextmanager
def serve(app, *, port=0):
    """Yield only after startup on our own pre-bound socket. Never attach to another process."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("Port must be between 0 and 65535.")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", port))
        bound = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, ws="none", log_level="warning",
                                               access_log=False, proxy_headers=False, log_config=None,
                                               timeout_graceful_shutdown=8))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]},
                                  name="deposit-renewal-http", daemon=True)
        thread.start()
        try:
            until = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() > until:
                    raise RuntimeError("Loopback startup failed")
                time.sleep(.01)
            yield Endpoint(bound, thread)
        finally:
            server.should_exit = True
            thread.join(12)
            if thread.is_alive():
                raise RuntimeError("HTTP server did not stop cleanly")
