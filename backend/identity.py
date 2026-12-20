"""Demonstration identity: access code -> short-lived signed session token -> trusted principal.

This is a HACKATHON DEMO mechanism, not production authentication. A code typed into a browser is
visible to that browser and its network tools while it is submitted. What it does guarantee is that
the principal (id, role, scope) comes from server-side configuration, never from the request body.

Configuration (all outside Git):
  BR_AUTH_SECRET          HMAC key for session tokens and for the stored code MACs.
  BR_DEMO_ACCOUNTS_FILE   JSON list of accounts; codes are stored only as HMAC-SHA256 values
                          (default: .demo/accounts.json). Create both with scripts/make_demo_identities.py.
If either is missing, every login and token check fails closed.
"""
import base64
import hashlib
import hmac
import json
import os
import threading
import time
from pathlib import Path

from .common import ApiError

DEFAULT_ACCOUNTS_FILE = Path(__file__).resolve().parent.parent / ".demo" / "accounts.json"
DEFAULT_TTL_SECONDS = 3 * 3600
MAX_FAILURES = 5
MAX_TRACKED_SOURCES = 1000
LOCKOUT_SECONDS = 60
MAX_CODE_LENGTH = 128
ROLES = ("OPERATOR", "SHELTER", "VOLUNTEER", "COORDINATOR")
SCOPE_KEYS = {"OPERATOR": "pointId", "SHELTER": "shelterId"}


def _unauthenticated(message="Sign in with a valid access code."):
    return ApiError(401, "UNAUTHENTICATED", message)


def _secret():
    secret = os.environ.get("BR_AUTH_SECRET", "")
    if len(secret) < 16:
        raise _unauthenticated("Sign-in is not configured on this server.")
    return secret.encode()


def code_mac(code, secret=None):
    """Keyed hash used to store and compare access codes. The raw code is never stored."""
    key = secret if secret is not None else _secret()
    return hmac.new(key, b"code:" + code.encode(), hashlib.sha256).hexdigest()


def _b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload_b64, secret):
    return _b64(hmac.new(secret, payload_b64.encode(), hashlib.sha256).digest())


def mint(principal, ttl=None, now=None):
    """Sign a session token for an already-trusted principal. Used by login and by the test helpers."""
    issued = int(now if now is not None else time.time())
    claims = {"sub": principal["id"], "role": principal["role"], "scope": principal.get("scope") or {},
              "name": principal.get("name") or principal["id"], "iat": issued,
              "exp": issued + int(ttl if ttl is not None else DEFAULT_TTL_SECONDS)}
    body = _b64(json.dumps(claims, sort_keys=True, separators=(",", ":")).encode())
    return f"{body}.{_sign(body, _secret())}", claims["exp"]


def verify(token, now=None):
    """Return the trusted principal for a valid, unexpired token; raise 401 otherwise."""
    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 2048:
        raise _unauthenticated()
    body, signature = token.split(".")
    if not signature.isascii() or not hmac.compare_digest(signature, _sign(body, _secret())):
        raise _unauthenticated()
    try:
        claims = json.loads(_unb64(body))
        principal = {"id": claims["sub"], "role": claims["role"], "scope": claims.get("scope") or {},
                     "name": claims.get("name") or claims["sub"]}
        expires = int(claims["exp"])
    except (ValueError, KeyError, TypeError) as err:
        raise _unauthenticated() from err
    if expires <= (now if now is not None else time.time()) or principal["role"] not in ROLES:
        raise _unauthenticated("Your session has expired. Sign in again.")
    if not isinstance(principal["id"], str) or not isinstance(principal["scope"], dict):
        raise _unauthenticated()
    return principal


# ------------------------------------------------------------------ accounts and login
_accounts_cache = {"path": None, "mtime": None, "rows": []}


def load_accounts():
    path = Path(os.environ.get("BR_DEMO_ACCOUNTS_FILE") or DEFAULT_ACCOUNTS_FILE)
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return []
    if _accounts_cache["path"] != str(path) or _accounts_cache["mtime"] != mtime:
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rows = []
        _accounts_cache.update(path=str(path), mtime=mtime, rows=rows if isinstance(rows, list) else [])
    return _accounts_cache["rows"]


class LoginThrottle:
    """Bounded failed-login attempts per source; a lockout also blocks correct codes until it ends."""

    def __init__(self, max_failures=MAX_FAILURES, lockout=LOCKOUT_SECONDS):
        self.max_failures, self.lockout = max_failures, lockout
        self._state, self._lock = {}, threading.Lock()

    def check(self, source, now=None):
        now = now if now is not None else time.time()
        with self._lock:
            _, locked_until = self._state.get(source, (0, 0))
            if locked_until > now:
                raise ApiError(429, "TOO_MANY_ATTEMPTS", "Too many wrong codes. Wait a minute and try again.")

    def failed(self, source, now=None):
        now = now if now is not None else time.time()
        with self._lock:
            if len(self._state) > MAX_TRACKED_SOURCES:  # keep memory bounded: forget expired lockouts and old counts
                self._state = {k: val for k, val in self._state.items() if val[1] > now}
            count, locked_until = self._state.get(source, (0, 0))
            count = 0 if locked_until and locked_until <= now else count
            count += 1
            self._state[source] = (0, now + self.lockout) if count >= self.max_failures else (count, 0)

    def succeeded(self, source):
        with self._lock:
            self._state.pop(source, None)


THROTTLE = LoginThrottle()


def login(code, source="unknown", now=None):
    """Exchange an access code for a session token. Returns (token, expiresAt, principal)."""
    THROTTLE.check(source, now)
    secret = _secret()
    if not isinstance(code, str) or not code or len(code) > MAX_CODE_LENGTH:
        THROTTLE.failed(source, now)
        raise _unauthenticated("That access code is not valid.")
    submitted = code_mac(code, secret)
    match = None
    for row in load_accounts():  # compare against every account, so timing does not reveal which matched
        stored = row.get("codeMac") if isinstance(row, dict) else None
        if isinstance(stored, str) and hmac.compare_digest(stored, submitted) and match is None:
            match = row
    if match is None or match.get("role") not in ROLES:
        THROTTLE.failed(source, now)
        raise _unauthenticated("That access code is not valid.")
    THROTTLE.succeeded(source)
    scope_key = SCOPE_KEYS.get(match["role"])
    scope = {scope_key: match["scope"]} if scope_key and match.get("scope") else {}
    principal = {"id": match["id"], "role": match["role"], "scope": scope, "name": match.get("name") or match["id"]}
    token, expires = mint(principal, now=now)
    return token, expires, principal
