"""Deterministic, explainable, greedy matching (research section 8). Pure: no I/O, no AI."""
from math import asin, cos, radians, sin, sqrt

BUNDLE_CAP = 20
RADIUS_KM = 15.0
URGENCY_RANK = {"URGENT": 0, "HIGH": 1, "NORMAL": 2}
GRADE_RANK = {"A": 0, "B": 1}


def haversine_km(lat1, lon1, lat2, lon2):
    d_lat, d_lon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(a))


def lot_fits(lot, request):
    """Hard constraints: same category and size band, and grade at least the request's minimum."""
    return (
        lot["category"] == request["category"]
        and lot["sizeBand"] == request["sizeBand"]
        and GRADE_RANK[lot["grade"]] <= GRADE_RANK[request["minGrade"]]
    )


def _reason(request, lot, point, shelter, distance, qty, left_before):
    item = request["category"].lower() + ("s" if request["category"] == "BLANKET" else "")
    if request["sizeBand"] != "NA":
        item = f"{request['sizeBand'].lower()} {item}"
    urgency = request["urgency"].lower()
    return (
        f"{shelter['name']} needs {item} ({urgency}, by {request['neededBy']}). "
        f"{point['name']} has grade {lot['grade']} stock {distance:.1f} km away; "
        f"this bundle takes {qty} of {left_before} unbundled."
    )


def propose(requests, lots, points, shelters, cap=BUNDLE_CAP, radius_km=RADIUS_KM):
    """Return proposals as dicts. Urgent and earlier requests first; nearest lots first."""
    open_requests = sorted(
        (r for r in requests if r["status"] == "OPEN" and r["outstanding"] > 0),
        key=lambda r: (URGENCY_RANK[r["urgency"]], r["neededBy"], r.get("createdAt", ""), r["id"]),
    )
    remaining = {(lot["pointId"], lot["id"]): lot["unbundled"] for lot in lots}
    proposals = []
    for request in open_requests:
        shelter = shelters.get(request["shelterId"])
        if not shelter:
            continue
        candidates = []
        for lot in lots:
            point = points.get(lot["pointId"])
            if not point or not lot_fits(lot, request) or remaining[(lot["pointId"], lot["id"])] <= 0:
                continue
            distance = haversine_km(point["lat"], point["lon"], shelter["lat"], shelter["lon"])
            if distance <= radius_km:
                candidates.append((distance, lot["pointId"], lot["id"], lot, point))
        candidates.sort(key=lambda c: c[:3])
        need = request["outstanding"]
        for distance, point_id, lot_id, lot, point in candidates:
            while need > 0 and remaining[(point_id, lot_id)] > 0:
                left = remaining[(point_id, lot_id)]
                qty = min(cap, need, left)
                proposals.append({
                    "requestId": request["id"], "shelterId": request["shelterId"], "pointId": point_id,
                    "lotId": lot_id, "quantity": qty, "distanceKm": round(distance, 1),
                    "reason": _reason(request, lot, point, shelter, distance, qty, left),
                })
                need -= qty
                remaining[(point_id, lot_id)] -= qty
    return proposals
