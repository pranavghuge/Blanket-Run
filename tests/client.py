"""API client used by the tests: in-process handler locally, HTTP against the deployed Function URL."""
import json
import os
import time
import uuid
from dataclasses import dataclass

from backend.perms import WRITE_ROLES


@dataclass(frozen=True)
class Resp:
    status: int
    body: dict

    def __getitem__(self, key):
        return self.body[key]


def actor(actor_id, role):
    return {"id": actor_id, "role": role}


CO = actor("CO-1", "COORDINATOR")
OP = actor("OP-1", "OPERATOR")


def vol(n):
    return actor(f"V{n}", "VOLUNTEER")


def shelter_actor(shelter_id):
    return actor(shelter_id, "SHELTER")


class Api:
    def __init__(self):
        self.url = os.environ.get("BR_API_URL")
        self._http = None

    def _send(self, body):
        if not self.url:
            from backend.app import handler

            resp = handler({"body": json.dumps(body)})
            return resp["statusCode"], json.loads(resp["body"])
        import httpx

        if self._http is None:
            self._http = httpx.Client(timeout=40)
        resp = self._http.post(self.url, json=body)
        return resp.status_code, resp.json()

    def call(self, action, who, payload=None, key=None, trace=None, retry=True):
        """Send one action. A 429/503 is retried with the SAME key, as a real client would."""
        body = {"action": action, "actor": who, "payload": payload or {}}
        if action in WRITE_ROLES:
            body["idempotencyKey"] = key or f"k-{uuid.uuid4().hex}"
        if trace:
            body["traceId"] = trace
        status, out = self._send(body)
        for attempt in range(6 if retry else 0):
            if status not in (429, 502, 503, 504):
                break
            time.sleep(0.1 * (attempt + 1))
            status, out = self._send(body)
        return Resp(status, out)

    def send_raw(self, body):
        status, out = self._send(body)
        return Resp(status, out)
