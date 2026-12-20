"""Terminal demo of the claim race (research section 22, 1:15-1:50).

Fires N volunteers at ONE bundle at the same moment, counts the outcomes in code, then replays the
winner's request with the same key to show that a retry returns the original result and creates nothing.

Usage:  py scripts/race.py --url https://<function-url>/ [--claimers 20]
"""
import argparse
import json
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from backend import identity  # noqa: E402  (BR_AUTH_SECRET: this harness signs demo sessions)

CO = {"id": "CO-1", "role": "COORDINATOR"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--claimers", type=int, default=20)
    args = parser.parse_args()
    tag = uuid.uuid4().hex[:6]
    trace = f"race-{tag}"
    http = httpx.Client(timeout=40, limits=httpx.Limits(max_connections=64))

    def send(action, who, payload, key=None):
        body = {"action": action, "payload": payload, "traceId": trace}
        headers = {"authorization": "Bearer " + identity.mint(who)[0]}
        if key:
            body["idempotencyKey"] = key
        resp = http.post(args.url, json=body, headers=headers)
        return resp.status_code, resp.json()

    point, shelter, lot, req = f"RP{tag}", f"RS{tag}", f"RL{tag}", f"RR{tag}"
    send("createPoint", CO, {"id": point, "name": "Race Point", "locality": "Northfield", "address": "1 Test Road", "lat": 12.97, "lon": 77.59}, f"race-p-{tag}")
    send("createShelter", CO, {"id": shelter, "name": "Race Shelter", "locality": "Eastside", "address": "2 Test Road", "lat": 12.98, "lon": 77.6}, f"race-s-{tag}")
    send("receive", {"id": f"OP-{tag}", "role": "OPERATOR", "scope": {"pointId": point}}, {"pointId": point, "lotId": lot, "category": "BLANKET", "grade": "A", "quantity": 20}, f"race-l-{tag}")
    send("createRequest", {"id": shelter, "role": "SHELTER", "scope": {"shelterId": shelter}}, {"shelterId": shelter, "requestId": req, "category": "BLANKET", "quantity": 20, "urgency": "URGENT", "neededBy": "2026-12-21"}, f"race-r-{tag}")
    status, out = send("allocate", CO, {"pointId": point, "lotId": lot, "shelterId": shelter, "requestId": req, "quantity": 20}, f"race-a-{tag}")
    if status != 201:
        sys.exit(f"setup failed: {status} {out}")
    bundle = out["bundleId"]
    print(f"Bundle {bundle}: 20 blankets, AVAILABLE. {args.claimers} volunteers claim it at once.\n")

    keys = {i: f"race-{tag}-{i}-{uuid.uuid4().hex[:6]}" for i in range(1, args.claimers + 1)}

    def claim(i):
        return i, *send("claim", {"id": f"V{i}", "role": "VOLUNTEER"}, {"bundleId": bundle}, keys[i])

    with ThreadPoolExecutor(max_workers=args.claimers) as pool:
        results = list(pool.map(claim, keys))
    wins = [(i, o) for i, s, o in results if s == 200]
    losses = [(i, o) for i, s, o in results if s == 409]
    other = [(i, s) for i, s, _ in results if s not in (200, 409)]
    for i, s, o in results:
        label = "RESERVED" if s == 200 else ("conflict: " + o.get("error", "")) if s == 409 else f"status {s}"
        print(f"  V{i:<3} -> HTTP {s}  {label}")
    print(f"\nOutcome counted in code: {len(wins)} success, {len(losses)} conflict, {len(other)} other")

    status, state = send("bundle", CO, {"bundleId": bundle})
    held = state["bundle"]
    print(f"Stored state (strongly consistent read): status={held['status']} version={held['version']} holder={held['reservedBy']}")
    ok = len(wins) == 1 and len(losses) == args.claimers - 1 and not other

    if wins:
        winner = wins[0][0]
        status, again = send("claim", {"id": f"V{winner}", "role": "VOLUNTEER"}, {"bundleId": bundle}, keys[winner])
        same = again.get("reservedUntil") == wins[0][1].get("reservedUntil")
        print(f"\nReplay of V{winner}'s request, same key: HTTP {status}, replay={again.get('replay')}, same result={same}")
        status, trail = send("trace", CO, {"bundleId": bundle})
        claims = [e for e in trail["items"] if e.get("type") == "CLAIM"]
        reservations = [e for e in trail["items"] if e.get("entity") == "RES"]
        print(f"Database after replay: {len(reservations)} reservation, {len(claims)} claim event")
        ok = ok and status == 200 and again.get("replay") is True and same and len(reservations) == 1 and len(claims) == 1
    print("\nRESULT:", "PASS" if ok else "FAIL")
    print(json.dumps({"traceId": trace, "bundle": bundle}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
