"""Device-local provider credentials, separate from portable files and backups."""
import ctypes
import json
import os
import re

from .providers import Failure, MODEL
from .workspace import atomic

PINNED = ("go", "openai", "anthropic", "gemini")


def crypt(data, provider, decrypt=False):
    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]

    raw = ctypes.create_string_buffer(data)
    src = Blob(len(data), ctypes.addressof(raw))
    binding = ("DepositRenewalLab/api/1/" + provider).encode()
    scope = ctypes.create_string_buffer(binding)
    entropy = Blob(len(binding), ctypes.addressof(scope))
    out = Blob()
    api = ctypes.windll.crypt32
    fn = api.CryptUnprotectData if decrypt else api.CryptProtectData
    try:
        if not fn(ctypes.byref(src), None, ctypes.byref(entropy), None, None, 1, ctypes.byref(out)):
            raise Failure("vault")
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.memset(raw, 0, len(data))
        if out.data:
            ctypes.memset(out.data, 0, out.size)
            ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.data))


class Vault:
    def __init__(self, home):
        self.home = home / "credentials"
        self.enabled = os.name == "nt"

    def path(self, provider):
        if not self.enabled or provider not in PINNED:
            raise Failure("vault")
        return self.home / (provider + ".dpapi")

    @staticmethod
    def validate(model, key):
        if (not isinstance(model, str) or not re.fullmatch(MODEL,model)
                or not isinstance(key, str) or not re.fullmatch(r"[!-~]{1,2048}",key)
                or model == key or (len(key)>=8 and key in model)):
            raise Failure("vault")

    def save(self, s):
        try:
            path = self.path(s.provider)
            key = s.key.get_secret_value()
            self.validate(s.model, key)
            sealed = crypt(json.dumps([s.model, key]).encode(), s.provider)
            if len(sealed)>16384:
                raise Failure("vault")
            atomic(path, sealed)
        except OSError:
            raise Failure("vault") from None

    def read(self, provider):
        path = self.path(provider)
        try:
            if path.stat().st_size > 16384:
                raise Failure("vault")
            model, key = json.loads(crypt(path.read_bytes(), provider, True))
            self.validate(model, key)
            return model, key
        except (OSError, TypeError, ValueError):
            raise Failure("vault") from None

    def inventory(self):
        return [k for k in PINNED if self.enabled and self.path(k).is_file()]

    def remove(self, provider):
        try:
            self.path(provider).unlink(missing_ok=True)
        except OSError:
            raise Failure("vault") from None
