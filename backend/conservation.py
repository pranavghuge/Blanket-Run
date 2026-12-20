"""Conservation check (invariant I11, repaired: see plan conflict C3). Pure over a list of items.

Lot:     received = unbundled + quarantined + missing + sum over live bundles of (qty - qtyMissing)
Bundle:  qty = qtyPickedUp + qtyMissing after pickup; qtyPickedUp = delivered + rejected + unaccounted after delivery
Request: qtyRequested = outstanding + qtyCommitted, and qtyCommitted equals what its bundles hold
"""
from collections import defaultdict

AT_POINT = ("AVAILABLE", "RESERVED")
IN_TRANSIT = ("PICKED_UP", "BLOCKED")
DELIVERED = ("DELIVERED", "DELIVERED_PARTIAL")
COUNTERS = ("received", "unbundled", "quarantined", "missing")


def units_in_bundle(bundle):
    if bundle["status"] in AT_POINT:
        return bundle["qty"]
    return bundle["qty"] - bundle.get("qtyMissing", 0)


def committed_by_bundle(bundle):
    status = bundle["status"]
    if status in AT_POINT:
        return bundle["qty"]
    if status in IN_TRANSIT:
        return bundle.get("qtyPickedUp", 0)
    if status in DELIVERED:
        return bundle.get("qtyDelivered", 0)
    return 0


def _bundle_problems(bundle):
    out, status = [], bundle["status"]
    if status in IN_TRANSIT + DELIVERED and bundle["qty"] != bundle.get("qtyPickedUp", 0) + bundle.get("qtyMissing", 0):
        out.append("qty != picked up + missing")
    if status in DELIVERED:
        split = bundle.get("qtyDelivered", 0) + bundle.get("qtyRejected", 0) + bundle.get("qtyUnaccounted", 0)
        if bundle.get("qtyPickedUp", 0) != split:
            out.append("picked up != delivered + rejected + unaccounted")
    return out


def check(items):
    lots = [i for i in items if i.get("entity") == "LOT"]
    bundles = [i for i in items if i.get("entity") == "BUNDLE"]
    requests = [i for i in items if i.get("entity") == "REQ"]
    problems, lot_rows, bundle_rows, request_rows = [], [], [], []

    by_lot = defaultdict(list)
    for bundle in bundles:
        by_lot[(bundle["pointId"], bundle["lotId"])].append(bundle)
    for lot in lots:
        live = [b for b in by_lot[(lot["pointId"], lot["id"])] if b["status"] != "CANCELLED"]
        actual = lot["unbundled"] + lot["quarantined"] + lot["missing"] + sum(units_in_bundle(b) for b in live)
        drift = actual - lot["received"]
        negative = [k for k in COUNTERS if lot[k] < 0]
        ok = drift == 0 and not negative
        lot_rows.append({"lotId": lot["id"], "pointId": lot["pointId"], "received": lot["received"],
                         "accountedFor": actual, "drift": drift, "ok": ok})
        if not ok:
            problems.append(f"lot {lot['id']}: drift {drift}" + (f", negative {negative}" if negative else ""))

    for bundle in bundles:
        found = _bundle_problems(bundle)
        bundle_rows.append({"bundleId": bundle["id"], "status": bundle["status"], "ok": not found})
        problems.extend(f"bundle {bundle['id']}: {msg}" for msg in found)

    by_request = defaultdict(list)
    for bundle in bundles:
        by_request[bundle["requestId"]].append(bundle)
    for req in requests:
        mine = by_request[req["id"]]
        committed = sum(committed_by_bundle(b) for b in mine)
        delivered = sum(b.get("qtyDelivered", 0) for b in mine if b["status"] in DELIVERED)
        found = []
        if req["qtyRequested"] != req["outstanding"] + req["qtyCommitted"]:
            found.append("requested != outstanding + committed")
        if req["qtyCommitted"] != committed:
            found.append(f"committed {req['qtyCommitted']} != bundles {committed}")
        if req["qtyDelivered"] != delivered:
            found.append(f"delivered {req['qtyDelivered']} != bundles {delivered}")
        request_rows.append({"requestId": req["id"], "ok": not found, "problems": found})
        problems.extend(f"request {req['id']}: {msg}" for msg in found)

    return {"ok": not problems, "lots": lot_rows, "bundles": bundle_rows, "requests": request_rows,
            "problems": problems}
