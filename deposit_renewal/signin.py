"""OpenAI OSS sign-in. Persist only public registration metadata. Tokens stay in RAM."""
import asyncio
from base64 import urlsafe_b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import time
from urllib.parse import urlencode
from uuid import uuid4

from .providers import Failure

ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
GRANT = "chatgpt.tokens.use.direct"
TOKEN = ISSUER + "/api/accounts/oauth/token"
CALLBACK = "/auth/callback"


def digest(s):
    return sha256(s.encode()).hexdigest()


class Login:
    def __init__(self, folder: Path, transport=None):
        self.file = folder / "chatgpt-registration.json"
        self.transport = transport
        self.pending = self.active = None
        self.models = []
        self.lock = asyncio.Lock()
        self.epoch = 0
        self.exchanging = None

    def waiting(self):
        return self.exchanging == self.epoch or bool(self.pending and self.pending[0] > time.monotonic())

    def begin(self, port):
        try:
            import jwt
            import httpx
            if not hasattr(jwt, "PyJWKSet"):
                raise ImportError
        except ImportError:
            raise Failure("dependency") from None
        if not self.file.exists():
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.persist(dict(host=uuid4().urn))
        reg = json.loads(self.file.read_text("utf-8"))
        verifier, state, nonce = (secrets.token_urlsafe(48) for _ in range(3))
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
        redirect = f"http://127.0.0.1:{port}{CALLBACK}"
        self.epoch += 1
        self.pending = (time.monotonic()+300, state, nonce, verifier, redirect, reg)
        params = dict(client_id=reg.get("client", "dynamic_agent_client"),
                      ext_agent_host_id=reg["host"], response_type="code", redirect_uri=redirect,
                      scope="openid profile email offline_access resource.invoke " + GRANT,
                      resource=RESOURCE, state=state, nonce=nonce,
                      code_challenge_method="S256", code_challenge=challenge)
        if "client" not in reg:
            params["agent_name_hint"] = "Deposit Renewal Lab"
        return ISSUER + "/api/accounts/authorize?" + urlencode(params)

    def persist(self, reg):
        tmp = self.file.with_suffix("." + secrets.token_hex(8))
        try:
            with open(tmp, "x", encoding="utf8", opener=lambda p, f: os.open(p, f, 0o600)) as out:
                json.dump(reg, out)
            tmp.replace(self.file)
        finally:
            tmp.unlink(missing_ok=True)

    def clear(self, forget=False):
        self.epoch += 1
        self.pending = self.active = None
        self.models = []
        if forget and self.file.exists():
            self.persist(dict(host=json.loads(self.file.read_text("utf8"))["host"]))

    def client(self):
        import httpx
        return httpx.AsyncClient(timeout=10, trust_env=False, transport=self.transport)

    @staticmethod
    def credentials(data, client):
        if not {GRANT, "resource.invoke"} <= set(data["scope"].split()) or not data["access_token"]:
            raise Failure("denied")
        return (client, data["access_token"], data.get("refresh_token"),
                time.monotonic() + int(data["expires_in"]))

    async def finish(self, params):
        epoch = self.epoch
        if self.exchanging == epoch:
            raise Failure("login")
        self.exchanging = epoch
        try:
            await self._exchange(params)
        finally:
            if self.exchanging == epoch:
                self.exchanging = None

    async def _exchange(self, params):
        import jwt
        if not self.pending:
            raise Failure("login")
        until, state, nonce, verifier, redirect, reg = self.pending
        if not secrets.compare_digest(params.get("state", ""), state):
            raise Failure("login")
        self.pending = None
        epoch = self.epoch
        cid = params.get("client_id", reg.get("client"))
        if ("error" in params or not params.get("code") or until <= time.monotonic()
                or not cid or cid == "dynamic_agent_client" or reg.get("client", cid) != cid):
            raise Failure("login")
        async with asyncio.timeout(25), self.client() as client:
            data = (await client.post(TOKEN, data=dict(client_id=cid, code=params["code"],
                    code_verifier=verifier, redirect_uri=redirect, resource=RESOURCE,
                    grant_type="authorization_code"))).raise_for_status().json()
            jwks = (await client.get(ISSUER + "/.well-known/jwks.json")).raise_for_status().json()
            signed = data["id_token"]
            kid = jwt.get_unverified_header(signed)["kid"]
            key = next(k.key for k in jwt.PyJWKSet.from_dict(jwks).keys if k.key_id == kid)
            claims = jwt.decode(signed, key, algorithms=["RS256"], issuer=ISSUER, audience=cid,
                                options={"require": ["sub", "exp", "nonce", "iss", "aud"]})
            subject = digest(claims["sub"])
            if (not secrets.compare_digest(claims["nonce"], nonce)
                    or reg.get("subject", subject) != subject):
                raise Failure("login")
            creds = self.credentials(data, cid)
            catalog = (await client.get(RESOURCE + "/models", headers={
                "Authorization": "Bearer " + creds[1]})).raise_for_status().json()
            models = [{"slug": m["slug"], "name": m.get("display_name") or m["slug"]}
                      for m in catalog["models"] if m["visibility"] == "list"]
            if epoch != self.epoch or not models:
                raise Failure("login")
            self.persist(dict(host=reg["host"], client=cid, subject=subject))
            self.models, self.active = models, creds

    async def token(self):
        async with self.lock:
            if self.active:
                cid, key, refresh, expires = self.active
                if time.monotonic() + 30 < expires:
                    return key
                if refresh:
                    epoch = self.epoch
                    try:
                        async with asyncio.timeout(12), self.client() as client:
                            data = (await client.post(TOKEN, data=dict(grant_type="refresh_token",
                                    refresh_token=refresh, client_id=cid,
                                    resource=RESOURCE))).raise_for_status().json()
                            creds = self.credentials(data, cid)
                            if self.epoch == epoch:
                                self.active = creds
                                return creds[1]
                    except Exception:
                        if epoch == self.epoch:
                            self.clear()
            raise Failure("login")
