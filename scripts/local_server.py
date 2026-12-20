"""Run the whole app locally: the real backend on an in-process DynamoDB emulator, plus the web UI.

Usage:  py scripts/local_server.py [--port 8787]      then open http://localhost:8787
Nothing here touches AWS. Data is seeded with the synthetic demo set and lives in memory.
"""
import argparse
import json
import mimetypes
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="ap-south-1",
                  AWS_REGION="ap-south-1", TABLE_NAME="blanket-run")

DEMO = ROOT / ".demo"
if not os.environ.get("BR_AUTH_SECRET") and (DEMO / "secret").is_file():
    os.environ["BR_AUTH_SECRET"] = (DEMO / "secret").read_text(encoding="utf-8").strip()
if not os.environ.get("BR_AUTH_SECRET") or not (DEMO / "accounts.json").is_file():
    sys.exit("No demo identities yet. Run:  py scripts/make_demo_identities.py   then start this server again.")

from moto import mock_aws  # noqa: E402
from moto.dynamodb.models import DynamoDBBackend  # noqa: E402

from backend import common, identity  # noqa: E402
from backend.app import handler  # noqa: E402
from infra.schema import table_spec  # noqa: E402
from scripts.seed_demo import seed  # noqa: E402

WEB = ROOT / "web"


def serialise_emulator():
    lock = threading.RLock()
    for name in ("put_item", "get_item", "update_item", "delete_item", "query", "scan", "transact_write_items"):
        original = getattr(DynamoDBBackend, name)

        def wrap(fn):
            def locked(self, *a, **k):
                with lock:
                    return fn(self, *a, **k)
            return locked

        setattr(DynamoDBBackend, name, wrap(original))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, status, body, ctype, extra=None):
        self.send_response(status)
        self.send_header("content-type", ctype)
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.send_header("x-content-type-options", "nosniff")
        self.send_header("content-security-policy", "default-src 'self'; frame-ancestors 'none'")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        name = "index.html" if self.path in ("/", "") else self.path.lstrip("/").split("?")[0]
        target = (WEB / name).resolve()
        if WEB not in target.parents or not target.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        return self._send(200, target.read_bytes(), ctype)

    def do_POST(self):
        if self.path != "/api":
            return self._send(404, b"not found", "text/plain")
        raw = self.rfile.read(int(self.headers.get("content-length", 0))).decode("utf-8", "replace")
        event = {"body": raw, "headers": {"authorization": self.headers.get("authorization", "")},
                 "requestContext": {"http": {"sourceIp": self.client_address[0]}}}
        resp = handler(event)
        extra = {"x-authz": resp["headers"]["x-authz"]} if "x-authz" in resp["headers"] else {}
        return self._send(resp["statusCode"], resp["body"].encode(), "application/json", extra)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    with mock_aws():
        serialise_emulator()
        common.reset_client()
        common.client().create_table(**table_spec("blanket-run"))

        def send(body, who):  # the seeder acts as the identity provider: it signs sessions for demo principals
            token = identity.mint(who)[0]
            resp = handler({"body": json.dumps(body), "headers": {"authorization": f"Bearer {token}"}})
            return resp["statusCode"], json.loads(resp["body"])

        failed = seed(send)
        print(f"Seeded demo data ({'ok' if not failed else str(failed) + ' failures'}). http://localhost:{args.port}")
        ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
