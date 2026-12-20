"""API client used by the tests: in-process handler locally, HTTP against the deployed Function URL."""
import json
import os
import time
import uuid
from dataclasses import dataclass

from backend import identity
from backend.perms import WRITE_ROLES


@dataclass(frozen=True)
class Resp:
    status: int
    body: dict

    def __getitem__(self, key):
        return self.body[key]


def actor(actor_id, role, scope=None):
    """A test principal. The client signs a session token for it; the body never carries the actor."""
    return {"id": actor_id, "role": role, "scope": scope or {}}


CO = actor("CO-1", "COORDINATOR")


def operator_actor(point_id, actor_id=None):
    """Collection-point staff bound to exactly one point."""
    return actor(actor_id or f"OP-{point_id}", "OPERATOR", {"pointId": point_id})


def vol(n):
    return actor(f"V{n}", "VOLUNTEER")


def shelter_actor(shelter_id):
    return actor(shelter_id, "SHELTER", {"shelterId": shelter_id})


def token_for(who):
    """Sign a session token for a test principal (stands in for a completed login)."""
    return identity.mint(who)[0]


class Api:
    def __init__(self):
        self.url = os.environ.get("BR_API_URL")
        self._http = None

    def _send(self, body, token=None):
        headers = {"authorization": f"Bearer {token}"} if token else {}
        if not self.url:
            from backend.app import handler

            resp = handler({"body": json.dumps(body), "headers": headers})
            self.last_headers = resp["headers"]
            return resp["statusCode"], json.loads(resp["body"])
        import httpx

        if self._http is None:
            self._http = httpx.Client(timeout=40)
        resp = self._http.post(self.url, json=body, headers=headers)
        self.last_headers = dict(resp.headers)
        return resp.status_code, resp.json()

    def call(self, action, who, payload=None, key=None, trace=None, retry=True):
        """Send one action. A 429/503 is retried with the SAME key, as a real client would."""
        body = {"action": action, "payload": payload or {}}
        token = token_for(who)
        if action in WRITE_ROLES:
            body["idempotencyKey"] = key or f"k-{uuid.uuid4().hex}"
        if trace:
            body["traceId"] = trace
        status, out = self._send(body, token)
        for attempt in range(6 if retry else 0):
            if status not in (429, 502, 503, 504):
                break
            time.sleep(0.1 * (attempt + 1))
            status, out = self._send(body, token)
        return Resp(status, out)

    def send_raw(self, body, who=None, token=None):
        """Send a hand-built body. `who` signs a session for that principal; `token` sends a token as given."""
        status, out = self._send(body, token if token is not None else (token_for(who) if who else None))
        return Resp(status, out)
