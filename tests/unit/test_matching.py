"""T-prop: the greedy matcher on the research section 8 example (3 points, 4 shelters, 5 lots, 4 requests)."""
from collections import Counter

from backend.matching import haversine_km, lot_fits, propose

POINTS = {
    "CP-A": {"id": "CP-A", "name": "Point A", "lat": 12.97, "lon": 77.59},
    "CP-B": {"id": "CP-B", "name": "Point B", "lat": 12.99, "lon": 77.62},
    "CP-C": {"id": "CP-C", "name": "Point C", "lat": 13.30, "lon": 77.90},
}
SHELTERS = {
    "SH-1": {"id": "SH-1", "name": "Shelter 1", "lat": 12.99, "lon": 77.63},
    "SH-2": {"id": "SH-2", "name": "Shelter 2", "lat": 12.96, "lon": 77.58},
    "SH-3": {"id": "SH-3", "name": "Shelter 3", "lat": 12.97, "lon": 77.60},
    "SH-4": {"id": "SH-4", "name": "Shelter 4", "lat": 12.98, "lon": 77.61},
}


def lot(lot_id, point, category, size, qty, grade="A"):
    return {"id": lot_id, "pointId": point, "category": category, "sizeBand": size, "grade": grade, "unbundled": qty}


LOTS = [
    lot("L1", "CP-A", "BLANKET", "NA", 112),
    lot("L2", "CP-A", "JACKET", "ADULT", 40),
    lot("L3", "CP-B", "BLANKET", "NA", 55),
    lot("L4", "CP-B", "JACKET", "CHILD", 30),
    lot("L5", "CP-C", "BLANKET", "NA", 45),
]


def request(req_id, shelter, urgency, category, size, qty, needed="2026-12-21", created="1"):
    return {"id": req_id, "shelterId": shelter, "urgency": urgency, "category": category, "sizeBand": size,
            "minGrade": "B", "outstanding": qty, "status": "OPEN", "neededBy": needed, "createdAt": created}


REQUESTS = [
    request("R4", "SH-4", "NORMAL", "JACKET", "CHILD", 20, created="4"),
    request("R2", "SH-2", "HIGH", "BLANKET", "NA", 50, created="2"),
    request("R3", "SH-3", "URGENT", "JACKET", "ADULT", 25, created="3"),
    request("R1", "SH-1", "URGENT", "BLANKET", "NA", 70, created="1"),
]


def test_research_example_yields_ten_bundles_and_165_units():
    out = propose(REQUESTS, LOTS, POINTS, SHELTERS)
    by_request = {r: [(p["pointId"], p["quantity"]) for p in out if p["requestId"] == r] for r in ("R1", "R3", "R2", "R4")}
    assert by_request["R1"] == [("CP-B", 20), ("CP-B", 20), ("CP-B", 15), ("CP-A", 15)]
    assert by_request["R3"] == [("CP-A", 20), ("CP-A", 5)]
    assert by_request["R2"] == [("CP-A", 20), ("CP-A", 20), ("CP-A", 10)]
    assert by_request["R4"] == [("CP-B", 20)]
    assert len(out) == 10 and sum(p["quantity"] for p in out) == 165
    left = Counter()
    for p in out:
        left[p["lotId"]] += p["quantity"]
    remaining = {l["id"]: l["unbundled"] - left[l["id"]] for l in LOTS}
    assert remaining == {"L1": 47, "L2": 15, "L3": 0, "L4": 10, "L5": 45}


def test_every_proposal_has_a_plain_language_reason():
    for p in propose(REQUESTS, LOTS, POINTS, SHELTERS):
        assert "needs" in p["reason"] and "km away" in p["reason"] and p["reason"].endswith(".")


def test_bundles_never_exceed_the_cap_or_the_stock():
    out = propose([request("R", "SH-1", "URGENT", "BLANKET", "NA", 1000)], LOTS, POINTS, SHELTERS, cap=7)
    assert max(p["quantity"] for p in out) == 7
    assert sum(p["quantity"] for p in out) == 112 + 55  # CP-C is outside the radius


def test_lots_outside_the_radius_or_wrong_grade_are_never_proposed():
    far = [lot("LF", "CP-C", "BLANKET", "NA", 100)]
    assert propose([request("R", "SH-1", "URGENT", "BLANKET", "NA", 10)], far, POINTS, SHELTERS) == []
    grade_b = [lot("LB", "CP-A", "BLANKET", "NA", 100, grade="B")]
    strict = {**request("R", "SH-1", "URGENT", "BLANKET", "NA", 10), "minGrade": "A"}
    assert propose([strict], grade_b, POINTS, SHELTERS) == []
    assert not lot_fits(grade_b[0], strict)


def test_closed_requests_and_empty_lots_are_skipped_and_input_is_not_mutated():
    closed = {**request("R", "SH-1", "URGENT", "BLANKET", "NA", 10), "status": "FULFILLED"}
    assert propose([closed], LOTS, POINTS, SHELTERS) == []
    before = [dict(l) for l in LOTS]
    propose(REQUESTS, LOTS, POINTS, SHELTERS)
    assert LOTS == before


def test_haversine_known_distance():
    assert abs(haversine_km(0, 0, 0, 1) - 111.19) < 0.1
