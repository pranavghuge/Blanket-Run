"""R2, R10, R12: versioned requests and demand changes that never disturb committed goods."""
from backend import common
from tests.client import CO, vol
from tests.helpers import Scenario, bundle_item, ok, snapshot


def _edit(api, s, version, qty, **extra):
    payload = {"shelterId": s.shelter, "requestId": s.req, "version": version, "quantity": qty, **extra}
    return api.call("editRequest", s.sh, payload)


def _versions(s):
    return common.query(f"SHELTER#{s.shelter}", f"REQV#{s.req}#")


def _exc(s):
    return common.get(f"EXC#OVER_COMMITTED-{s.req}", "META")


def test_c04_create_and_edit_writes_an_immutable_version_each_time(api):
    s = Scenario(api, lot_qty=0, req_qty=40)
    body = ok(_edit(api, s, 1, 50, reason="more people arriving"))
    assert body["version"] == 2
    head = s.req_item()
    assert (head["qtyRequested"], head["outstanding"], head["version"]) == (50, 50, 2)
    versions = _versions(s)
    assert [(x["version"], x["qtyRequested"]) for x in versions] == [(1, 40), (2, 50)]
    assert versions[1]["actor"] == s.shelter and versions[1]["reason"] == "more people arriving"
    history = ok(api.call("requestHistory", s.sh, {"shelterId": s.shelter, "requestId": s.req}))
    assert [x["version"] for x in history["versions"]] == [1, 2]


def test_e09_demand_rises_and_falls_before_allocation(api):
    s = Scenario(api, lot_qty=0, req_qty=30)
    ok(_edit(api, s, 1, 50))
    assert s.req_item()["outstanding"] == 50
    ok(_edit(api, s, 2, 10))
    head = s.req_item()
    assert (head["version"], head["outstanding"], head["qtyCommitted"]) == (3, 10, 0)
    assert len(_versions(s)) == 3 and common.query(f"POINT#{s.point}", "LOT#") == []


def test_e18_stale_editor_is_rejected_not_overwritten(api):
    s = Scenario(api, lot_qty=0, req_qty=30)
    ok(_edit(api, s, 1, 31))
    ok(_edit(api, s, 2, 32))  # the request is now at version 3, read by two editors
    ok(_edit(api, s, 3, 33))  # editor A saves at v3 and gets v4
    stale = _edit(api, s, 3, 99)  # editor B still holds v3
    assert stale.status == 409 and stale["error"] == "STALE_VERSION"
    assert stale["current"]["version"] == 4
    head = s.req_item()
    assert head["version"] == 4 and head["qtyRequested"] == 33 and len(_versions(s)) == 4


def test_e10_demand_changes_after_allocation_flags_only_safe_stock(api):
    s = Scenario(api, lot_qty=60, req_qty=30)
    b1 = s.bundle(20)
    snap = snapshot(b1)
    body = ok(_edit(api, s, 1, 10))
    assert s.req_item()["outstanding"] == -10 and body["evaluation"]["overCommitted"] is True
    exc = _exc(s)
    assert exc["status"] == "OPEN" and exc["safeBundles"] == [b1] and exc["protectedBundles"] == []
    assert snapshot(b1) == snap  # the bundle was never touched

    up = Scenario(api, lot_qty=60, req_qty=30)
    up.bundle(20)
    ok(_edit(api, up, 1, 60))
    assert up.req_item()["outstanding"] == 40 and _exc(up) is None
    assert len([b for b in common.query(f"POINT#{up.point}", "LOT#")]) == 1  # no automatic bundle


def test_e11_reserved_bundle_is_protected_and_volunteer_not_cancelled(api):
    s = Scenario(api, lot_qty=60, req_qty=30)
    b1 = s.reserved(vol(1))
    ok(_edit(api, s, 1, 5))
    b = bundle_item(b1)
    assert b["status"] == "RESERVED" and b["version"] == 2 and b["reservedBy"] == "V1"
    exc = _exc(s)
    assert exc["safeBundles"] == [] and exc["protectedBundles"][0]["id"] == b1


def test_e12_goods_in_transit_survive_a_demand_drop_to_zero(api):
    s = Scenario(api, lot_qty=60, req_qty=30)
    b1 = s.picked(vol(1))
    lot_before = s.lot_item()
    ok(_edit(api, s, 1, 0))
    assert bundle_item(b1)["status"] == "PICKED_UP" and bundle_item(b1)["version"] == 3
    assert s.lot_item() == lot_before
    exc = _exc(s)
    assert exc["status"] == "OPEN" and exc["protectedBundles"][0]["status"] == "PICKED_UP"
    s.assert_conserved()
    ok(api.call("confirmDelivery", s.sh, {"bundleId": b1, "delivered": 20}))
    assert bundle_item(b1)["status"] == "DELIVERED"


def test_b04_evaluation_only_changes_exceptions(api):
    s = Scenario(api, lot_qty=60, req_qty=60)
    available = s.bundle(20)
    reserved = s.reserved(vol(1))
    picked = s.picked(vol(2))
    ok(_edit(api, s, 1, 10))
    before = {b: bundle_item(b) for b in (available, reserved, picked)}
    for _ in range(2):
        ok(api.call("evaluateRequest", CO, {"shelterId": s.shelter, "requestId": s.req}))
    assert {b: bundle_item(b) for b in before} == before
    exc = _exc(s)
    assert exc["safeBundles"] == [available]
    assert {p["id"] for p in exc["protectedBundles"]} == {reserved, picked}


def test_e16_duplicate_allocation_and_duplicate_evaluation_create_one_of_each(api):
    s = Scenario(api, lot_qty=60, req_qty=30)
    first = ok(s.allocate(20, key="e16-allocate-key"))
    second = s.allocate(20, key="e16-allocate-key")
    assert second.status == 200 and second["replay"] and second["bundleId"] == first["bundleId"]
    assert len(common.scan("BUNDLE", requestId=s.req)) == 1 and s.lot_item()["unbundled"] == 40
    ok(_edit(api, s, 1, 10))
    for _ in range(2):
        ok(api.call("evaluateRequest", CO, {"shelterId": s.shelter, "requestId": s.req}))
    assert len(common.scan("EXC", requestId=s.req)) == 1


def test_t_exc_coordinator_dissolves_the_safe_bundle_and_resolves_exceptions(api):
    s = Scenario(api, lot_qty=60, req_qty=30)
    b1 = s.bundle(20)
    ok(_edit(api, s, 1, 10))
    listed = ok(api.call("exceptions", CO, {"requestId": s.req}))
    assert listed["count"] == 1 and listed["exceptions"][0]["options"][0]["bundleId"] == b1

    body = ok(api.call("dissolve", CO, {"bundleId": b1, "reason": "need dropped"}))
    assert body["returnedToStock"] == 20
    assert bundle_item(b1)["status"] == "CANCELLED" and "gsi1pk" not in bundle_item(b1)
    assert s.lot_item()["unbundled"] == 60 and s.req_item()["outstanding"] == 10
    assert _exc(s)["status"] == "RESOLVED"  # demand is back within commitments
    s.assert_conserved()
    assert api.call("dissolve", CO, {"bundleId": b1}).status == 409

    short = Scenario(api)
    bid = short.reserved(vol(1))
    ok(api.call("confirmPickup", vol(1), {"bundleId": bid, "actualQty": 18}))
    ok(api.call("resolveException", CO, {"exceptionId": f"PICKUP_SHORT-{bid}", "note": "recounted at the point"}))
    assert common.get(f"EXC#PICKUP_SHORT-{bid}", "META")["status"] == "RESOLVED"
    again = api.call("resolveException", CO, {"exceptionId": f"PICKUP_SHORT-{bid}", "note": "again"})
    assert again.status == 409
    assert ok(api.call("exceptions", CO, {"bundleId": bid}))["count"] == 0


def test_request_rules(api):
    s = Scenario(api, lot_qty=0, req_qty=30)
    assert api.call("createRequest", s.sh, {"shelterId": "other", "requestId": "Rx", "category": "BLANKET",
                                            "quantity": 5, "urgency": "HIGH", "neededBy": "2026-12-21"}).status == 403
    assert _edit(api, s, 1, -1).status == 400
    dup = api.call("createRequest", s.sh, {"shelterId": s.shelter, "requestId": s.req, "category": "BLANKET",
                                           "quantity": 5, "urgency": "HIGH", "neededBy": "2026-12-21"})
    assert dup.status == 409
