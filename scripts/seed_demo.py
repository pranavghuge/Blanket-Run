"""Seed synthetic demo data (fictional places only). Safe to re-run: fixed idempotency keys replay.

Usage:  py scripts/seed_demo.py --url https://<function-url>/
"""
import argparse
import sys

CO = {"id": "CO-1", "role": "COORDINATOR"}
OP = {"id": "OP-1", "role": "OPERATOR"}

POINTS = [
    ("CP-A", "Northfield Hall", "Northfield", "12 Depot Road", 12.97, 77.59),
    ("CP-B", "Riverside Church", "Riverside", "4 Mill Lane", 12.99, 77.62),
    ("CP-C", "Hilltop School", "Hilltop", "88 Ridge Street", 13.30, 77.90),
]
SHELTERS = [
    ("SH-1", "Harbour Night Shelter", "Riverside", "21 Quay Street", 12.99, 77.63, "17:00-20:00"),
    ("SH-2", "Maple Family Refuge", "Northfield", "7 Maple Court", 12.96, 77.58, "16:00-19:00"),
    ("SH-3", "Station Street Hostel", "Central", "3 Station Street", 12.97, 77.60, "18:00-21:00"),
    ("SH-4", "Little Lanterns Home", "Riverside", "15 Lantern Way", 12.98, 77.61, "15:00-18:00"),
]
LOTS = [  # lot, point, category, size, grade, quantity
    ("L1", "CP-A", "BLANKET", "NA", "A", 112),
    ("L2", "CP-A", "JACKET", "ADULT", "A", 40),
    ("L3", "CP-B", "BLANKET", "NA", "A", 55),
    ("L4", "CP-B", "JACKET", "CHILD", "A", 30),
    ("L5", "CP-C", "BLANKET", "NA", "A", 45),
]
REQUESTS = [  # request, shelter, category, size, quantity, urgency, needed by
    ("R1", "SH-1", "BLANKET", "NA", 70, "URGENT", "2026-12-21"),
    ("R2", "SH-2", "BLANKET", "NA", 50, "HIGH", "2026-12-22"),
    ("R3", "SH-3", "JACKET", "ADULT", 25, "URGENT", "2026-12-21"),
    ("R4", "SH-4", "JACKET", "CHILD", 20, "NORMAL", "2026-12-23"),
]


def seed(send):
    """`send(body) -> (status, json)`. Returns the number of failed calls."""
    failures = 0

    def go(action, who, payload, key):
        nonlocal failures
        status, out = send({"action": action, "actor": who, "payload": payload, "idempotencyKey": key})
        if status >= 300 and out.get("error") != "ALREADY_EXISTS":
            failures += 1
            sys.stderr.write(f"{action} {key}: {status} {out}\n")

    for pid, name, locality, address, lat, lon in POINTS:
        go("createPoint", CO, {"id": pid, "name": name, "locality": locality, "address": address, "lat": lat, "lon": lon},
           f"seed-point-{pid}")
    for sid, name, locality, address, lat, lon, window in SHELTERS:
        go("createShelter", CO, {"id": sid, "name": name, "locality": locality, "address": address, "lat": lat,
                                 "lon": lon, "receivingWindow": window}, f"seed-shelter-{sid}")
    for lot, point, category, size, grade, qty in LOTS:
        payload = {"pointId": point, "lotId": lot, "category": category, "grade": grade, "quantity": qty}
        if category == "JACKET":
            payload["sizeBand"] = size
        go("receive", OP, payload, f"seed-lot-{lot}")
    for req, shelter, category, size, qty, urgency, needed in REQUESTS:
        payload = {"shelterId": shelter, "requestId": req, "category": category, "quantity": qty,
                   "urgency": urgency, "neededBy": needed}
        if category == "JACKET":
            payload["sizeBand"] = size
        go("createRequest", {"id": shelter, "role": "SHELTER"}, payload, f"seed-request-{req}")
    return failures


def main():
    import httpx

    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    args = parser.parse_args()
    with httpx.Client(timeout=30) as http:
        def send(body):
            resp = http.post(args.url, json=body)
            return resp.status_code, resp.json()

        failed = seed(send)
    print("seeded" if not failed else f"{failed} calls failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
