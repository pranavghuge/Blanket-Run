"""Read-side helpers that need whole-table views: proposals (R3) and the conservation panel (R11)."""
from . import validate as v
from .common import iso, now, query, scan
from .conservation import check
from .matching import propose


def proposals(ctx):
    p = ctx.payload
    requests = scan("REQ", status="OPEN")
    if p.get("shelterId"):
        requests = [r for r in requests if r["shelterId"] == v.ident(p, "shelterId")]
    if p.get("requestId"):
        requests = [r for r in requests if r["id"] == v.ident(p, "requestId")]
    lots = [lot for lot in scan("LOT") if lot["unbundled"] > 0]
    if p.get("pointId"):
        lots = [lot for lot in lots if lot["pointId"] == v.ident(p, "pointId")]
    points = {x["id"]: x for x in scan("POINT")}
    shelters = {x["id"]: x for x in scan("SHELTER")}
    rows = propose(requests, lots, points, shelters)
    return 200, {"proposals": rows, "count": len(rows), "asOf": iso(now())}


def load_items(point_id=None, shelter_id=None):
    """Collect the items a conservation check needs. No scope means the whole table."""
    if point_id is None and shelter_id is None:
        return scan("LOT") + scan("BUNDLE") + scan("REQ")
    items, seen = [], set()
    if point_id:
        items += query(f"POINT#{point_id}", "LOT#")
        bundles = scan("BUNDLE", pointId=point_id)
    else:
        bundles = []
    if shelter_id:
        items += query(f"SHELTER#{shelter_id}", "REQ#")
        bundles += scan("BUNDLE", shelterId=shelter_id)
    for bundle in bundles:
        if bundle["id"] not in seen:
            seen.add(bundle["id"])
            items.append(bundle)
    return items


def conservation(ctx):
    p = ctx.payload
    point_id = v.ident(p, "pointId", required=False)
    shelter_id = v.ident(p, "shelterId", required=False)
    report = check(load_items(point_id, shelter_id))
    report["asOf"] = iso(now())
    return 200, report
