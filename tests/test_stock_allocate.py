"""R1, R3, R4, R6, R11: stock by collection point, explainable proposals, atomic allocation."""
from concurrent.futures import ThreadPoolExecutor

from backend import common
from tests.client import CO, shelter_actor, vol
from tests.helpers import Scenario, bundle_item, items_of, ok, snapshot, uid


def test_t_stock_every_bucket_is_separate(api):
    s = Scenario(api, lot_qty=100, req_qty=60)
    ok(api.call("quarantine", s.op, {"pointId": s.point, "lotId": s.lot, "quantity": 8, "reason": "WET"}))
    s.bundle(20)
    reserved = s.reserved(vol(1))
    s.picked(vol(2), actual=18)
    ok(api.call("receive", s.op, {"pointId": s.point, "lotId": uid("L"), "category": "JACKET", "sizeBand": "ADULT",
                                "grade": "B", "quantity": 12}))
    out = ok(api.call("stock", s.op, {"pointId": s.point}))
    lot = next(row for row in out["lots"] if row["lotId"] == s.lot)
    assert (lot["received"], lot["unbundled"], lot["quarantined"], lot["missing"]) == (100, 32, 8, 2)
    assert (lot["bundledAtPoint"], lot["inTransit"]) == (40, 18)
    assert len(out["lots"]) == 2 and len(out["waiting"]) == 2
    assert reserved in {w["bundleId"] for w in out["waiting"]}
    s.assert_conserved()


def test_c03_allocation_moves_lot_and_request_counters_together(api):
    s = Scenario(api, lot_qty=60, req_qty=30)
    body = ok(s.allocate(20, key="c03-allocate-key"), 201)
    b = bundle_item(body["bundleId"])
    assert (b["status"], b["qty"], b["version"], b["gsi1pk"]) == ("AVAILABLE", 20, 1, "AVAIL")
    assert s.lot_item()["unbundled"] == 40
    req = s.req_item()
    assert (req["outstanding"], req["qtyCommitted"]) == (10, 20)
    assert [e["type"] for e in items_of(b["id"], "EVT#")] == ["ALLOCATE"]
    s.assert_conserved()


def test_e02a_two_coordinators_allocating_the_last_stock_one_wins(api):
    s = Scenario(api, lot_qty=30, req_qty=60)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: s.allocate(20), range(2)))
    assert sorted(r.status for r in results) == [201, 409]
    assert s.lot_item()["unbundled"] == 10 and s.req_item()["outstanding"] == 40
    loser = next(r for r in results if r.status == 409)
    assert loser["error"] == "INSUFFICIENT_STOCK" and "Only 10 left" in loser["message"]


def test_e02b_ten_parallel_allocations_never_exceed_stock(api):
    s = Scenario(api, lot_qty=30, req_qty=60)
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda _: s.allocate(5), range(10)))
    wins = [r for r in results if r.status == 201]
    assert len(wins) == 6 and sorted({r.status for r in results}) == [201, 409]
    assert s.lot_item()["unbundled"] == 0 and s.req_item()["outstanding"] == 30
    assert len(common.scan("BUNDLE", lotId=s.lot, pointId=s.point)) == 6
    s.assert_conserved()


def test_e05_a_failed_allocation_changes_nothing(api):
    s = Scenario(api, lot_qty=10, req_qty=30)
    snap = snapshot(scenario=s)
    resp = s.allocate(20)
    assert resp.status == 409 and "Only 10 left" in resp["message"]
    assert snapshot(scenario=s) == snap and common.scan("BUNDLE", lotId=s.lot, pointId=s.point) == []


def test_allocation_cannot_exceed_the_request_or_the_bundle_cap(api):
    s = Scenario(api, lot_qty=60, req_qty=15)
    over = s.allocate(16)
    assert over.status == 409 and over["error"] == "EXCEEDS_REQUEST"
    assert s.allocate(21).status == 400
    ok(s.allocate(15))
    assert s.req_item()["outstanding"] == 0


def test_t_constraint_wrong_item_size_or_grade_is_refused(api):
    jackets = Scenario(api, lot_qty=30, req_qty=0, category="JACKET", size="ADULT")
    request = {"shelterId": jackets.shelter, "requestId": jackets.req, "category": "BLANKET", "quantity": 20,
               "urgency": "HIGH", "neededBy": "2026-12-21"}
    ok(api.call("createRequest", jackets.sh, request))
    snap = snapshot(scenario=jackets)
    resp = jackets.allocate(10)
    assert resp.status == 409 and resp["error"] == "CONSTRAINT_MISMATCH"
    assert snapshot(scenario=jackets) == snap

    grade_b = Scenario(api, lot_qty=30, req_qty=20, grade="B", min_grade="A")
    assert grade_b.allocate(10)["error"] == "CONSTRAINT_MISMATCH"


def test_t_prop_proposals_carry_a_plain_reason_and_confirm_into_bundles(api):
    s = Scenario(api, lot_qty=60, req_qty=45)
    out = ok(api.call("proposals", CO, {"pointId": s.point, "requestId": s.req}))
    assert [p["quantity"] for p in out["proposals"]] == [20, 20, 5]
    assert all(p["reason"] and s.point in p["reason"] or "Point" in p["reason"] for p in out["proposals"])
    for proposal in out["proposals"]:
        ok(api.call("allocate", CO, {k: proposal[k] for k in ("pointId", "lotId", "shelterId", "requestId")}
                    | {"quantity": proposal["quantity"]}))
    assert s.req_item()["outstanding"] == 0 and s.lot_item()["unbundled"] == 15
    assert ok(api.call("proposals", CO, {"pointId": s.point, "requestId": s.req}))["count"] == 0
    s.assert_conserved()


def test_b05_adjustments_need_a_reason_and_stay_conserved(api):
    s = Scenario(api, lot_qty=20, req_qty=0)
    base = {"pointId": s.point, "lotId": s.lot}
    assert api.call("adjust", s.op, {**base, "delta": -3}).status == 400
    assert s.lot_item()["unbundled"] == 20
    ok(api.call("adjust", s.op, {**base, "delta": -3, "reason": "recount found 3 fewer"}))
    lot = s.lot_item()
    assert (lot["unbundled"], lot["missing"]) == (17, 3)
    s.assert_conserved()
    ok(api.call("adjust", s.op, {**base, "delta": 3, "reason": "found behind the shelf"}))
    assert (s.lot_item()["unbundled"], s.lot_item()["missing"]) == (20, 0)
    assert api.call("adjust", s.op, {**base, "delta": 1, "reason": "invented"}).status == 409
    reasons = [m["reason"] for m in common.query(f"POINT#{s.point}", "MOV#") if m["type"] == "ADJUST"]
    assert reasons == ["recount found 3 fewer", "found behind the shelf"]
    s.assert_conserved()


def test_quarantine_and_receive_rules(api):
    s = Scenario(api, lot_qty=10, req_qty=0)
    base = {"pointId": s.point, "lotId": s.lot}
    assert api.call("quarantine", s.op, {**base, "quantity": 11, "reason": "WET"}).status == 409
    assert api.call("quarantine", s.op, {**base, "quantity": 2, "reason": "MOULDY"}).status == 400
    ok(api.call("quarantine", s.op, {**base, "quantity": 2, "reason": "DAMAGED"}))
    assert (s.lot_item()["unbundled"], s.lot_item()["quarantined"]) == (8, 2)
    ok(api.call("receive", s.op, {**base, "category": "BLANKET", "grade": "A", "quantity": 5}))
    assert s.lot_item()["received"] == 15
    other = api.call("receive", s.op, {**base, "category": "BLANKET", "grade": "B", "quantity": 5})
    assert other.status == 409 and other["error"] == "LOT_MISMATCH"
    s.assert_conserved()


def test_b01_unauthorised_roles_are_blocked_and_nothing_is_written(api):
    s = Scenario(api, lot_qty=30, req_qty=30)
    bid = s.bundle(10)
    snap = snapshot(bid, scenario=s)
    base = {"pointId": s.point, "lotId": s.lot}
    attempts = [
        api.call("receive", vol(1), {**base, "category": "BLANKET", "grade": "A", "quantity": 5}),
        api.call("allocate", s.sh, {**base, "shelterId": s.shelter, "requestId": s.req, "quantity": 5}),
        api.call("editRequest", vol(1), {"shelterId": s.shelter, "requestId": s.req, "version": 1, "quantity": 5}),
        api.call("claim", s.op, {"bundleId": bid}),
        api.call("claim", shelter_actor(s.shelter), {"bundleId": bid}),
        api.call("resolveException", vol(1), {"exceptionId": "X", "note": "n"}),
    ]
    assert [a.status for a in attempts] == [403] * 6
    assert snapshot(bid, scenario=s) == snap
