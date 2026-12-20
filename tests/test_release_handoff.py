"""R8, R9, R11, R12: release before pickup, goods never silently return, pickup and delivery accounting."""
from backend import common
from tests.client import CO, shelter_actor, vol
from tests.helpers import Scenario, bundle_item, items_of, ok, snapshot


def _events(bid, kind):
    return [e for e in items_of(bid, "EVT#") if e["type"] == kind]


def test_e06_release_before_pickup_restores_the_bundle_and_touches_no_counter(api):
    s = Scenario(api)
    bid = s.reserved(vol(1))
    lot_before, req_before = s.lot_item(), s.req_item()
    ok(api.call("release", vol(1), {"bundleId": bid}))
    b = bundle_item(bid)
    assert b["status"] == "AVAILABLE" and b["version"] == 3 and b["gsi1pk"] == "AVAIL"
    assert "reservedBy" not in b and "reservationId" not in b
    assert [r["status"] for r in items_of(bid, "RES#")] == ["RELEASED"]
    assert len(_events(bid, "RELEASE")) == 1
    assert s.lot_item() == lot_before and s.req_item() == req_before
    s.assert_conserved()


def test_e07_repeated_release_does_not_restore_twice(api):
    s = Scenario(api)
    bid = s.reserved(vol(1))
    ok(api.call("release", vol(1), {"bundleId": bid}, key="e07-release-key"))
    snap = snapshot(bid, scenario=s)
    replay = api.call("release", vol(1), {"bundleId": bid}, key="e07-release-key")
    assert replay.status == 200 and replay["replay"] is True
    fresh = api.call("release", vol(1), {"bundleId": bid})
    assert fresh.status == 409 and fresh["error"] == "ALREADY_RELEASED"
    assert snapshot(bid, scenario=s) == snap and len(_events(bid, "RELEASE")) == 1


def test_e08_goods_picked_up_never_return_to_the_point(api):
    s = Scenario(api)
    bid = s.picked(vol(1))
    lot_before = s.lot_item()
    resp = api.call("release", vol(1), {"bundleId": bid})
    assert resp.status == 409 and resp["error"] == "GOODS_WITH_YOU"
    b = bundle_item(bid)
    assert b["status"] == "PICKED_UP" and "gsi1pk" not in b and s.lot_item() == lot_before

    blocked = ok(api.call("cannotContinue", vol(1), {"bundleId": bid, "reason": "van broke down"}))
    assert blocked["bundle"]["status"] == "BLOCKED"
    assert bundle_item(bid)["status"] == "BLOCKED" and s.lot_item() == lot_before
    exc = common.get(f"EXC#BLOCKED-{bid}", "META")
    assert exc["status"] == "OPEN" and exc["severity"] == "HIGH"
    again = api.call("release", vol(1), {"bundleId": bid})
    assert again["error"] == "GOODS_WITH_YOU"
    s.assert_conserved()


def test_b02_only_the_holder_or_a_coordinator_with_reason_can_release(api):
    s = Scenario(api)
    bid = s.reserved(vol(1))
    snap = snapshot(bid, scenario=s)
    assert api.call("release", vol(2), {"bundleId": bid}).status == 403
    assert snapshot(bid, scenario=s) == snap
    assert api.call("release", CO, {"bundleId": bid}).status == 400
    ok(api.call("release", CO, {"bundleId": bid, "reason": "volunteer unreachable"}))
    event = _events(bid, "RELEASE")[0]
    assert event["actor"] == "CO-1" and event["reason"] == "volunteer unreachable"


def test_c05_pickup_at_exact_quantity(api):
    s = Scenario(api)
    bid = s.reserved(vol(1))
    reservation = items_of(bid, "RES#")[0]
    ok(api.call("confirmPickup", vol(1), {"bundleId": bid, "actualQty": 20}))
    b = bundle_item(bid)
    assert (b["status"], b["qtyPickedUp"], b["qtyMissing"]) == ("PICKED_UP", 20, 0)
    assert common.get(f"BUNDLE#{bid}", f"RES#{reservation['id']}")["status"] == "CONSUMED"
    assert common.get(f"EXC#PICKUP_SHORT-{bid}", "META") is None
    s.assert_conserved()


def test_c06_full_delivery(api):
    s = Scenario(api)
    bid = s.picked(vol(1))
    ok(api.call("confirmDelivery", s.sh, {"bundleId": bid, "delivered": 20, "rejected": 0}))
    assert bundle_item(bid)["status"] == "DELIVERED"
    req = s.req_item()
    assert (req["qtyDelivered"], req["qtyCommitted"], req["outstanding"]) == (20, 20, 40)
    s.assert_conserved()


def test_e13_short_pickup_opens_an_exception_and_conservation_still_balances(api):
    s = Scenario(api)
    bid = s.reserved(vol(1))
    body = ok(api.call("confirmPickup", vol(1), {"bundleId": bid, "actualQty": 17}))
    assert body["missing"] == 3
    b = bundle_item(bid)
    assert (b["qtyPickedUp"], b["qtyMissing"]) == (17, 3)
    assert s.lot_item()["missing"] == 3
    req = s.req_item()
    assert (req["outstanding"], req["qtyCommitted"]) == (43, 17)
    exc = common.get(f"EXC#PICKUP_SHORT-{bid}", "META")
    assert exc["status"] == "OPEN" and exc["missing"] == 3
    s.assert_conserved()


def test_e14_partial_delivery_reopens_demand_and_opens_an_exception(api):
    s = Scenario(api)
    bid = s.picked(vol(1), qty=20, actual=17)
    body = ok(api.call("confirmDelivery", s.sh, {"bundleId": bid, "delivered": 12, "rejected": 2}))
    assert body["unaccounted"] == 3
    b = bundle_item(bid)
    assert (b["status"], b["qtyDelivered"], b["qtyRejected"], b["qtyUnaccounted"]) == ("DELIVERED_PARTIAL", 12, 2, 3)
    req = s.req_item()
    assert (req["qtyDelivered"], req["qtyCommitted"], req["outstanding"]) == (12, 12, 48)
    assert common.get(f"EXC#PARTIAL_DELIVERY-{bid}", "META")["status"] == "OPEN"
    s.assert_conserved()


def test_b03_blocking_needs_a_reason_the_holder_and_goods_in_transit(api):
    s = Scenario(api)
    bid = s.picked(vol(1))
    assert api.call("cannotContinue", vol(1), {"bundleId": bid}).status == 400
    assert api.call("cannotContinue", vol(2), {"bundleId": bid, "reason": "not mine"}).status == 403
    ok(api.call("cannotContinue", CO, {"bundleId": bid, "reason": "shelter closed for the night"}))
    assert bundle_item(bid)["status"] == "BLOCKED"
    reserved = s.reserved(vol(3))
    assert api.call("cannotContinue", vol(3), {"bundleId": reserved, "reason": "x"}).status == 409


def test_delivery_rules(api):
    s = Scenario(api)
    bid = s.picked(vol(1))
    other = shelter_actor("someone-else")
    assert api.call("confirmDelivery", other, {"bundleId": bid, "delivered": 20}).status == 403
    assert api.call("confirmDelivery", s.sh, {"bundleId": bid, "delivered": 15, "rejected": 10}).status == 400
    assert api.call("confirmDelivery", s.sh, {"bundleId": bid, "delivered": 21}).status == 400
    reserved = s.reserved(vol(2))
    assert api.call("confirmDelivery", s.sh, {"bundleId": reserved, "delivered": 5}).status in (400, 409)
    assert bundle_item(bid)["status"] == "PICKED_UP"


def test_pickup_rules(api):
    s = Scenario(api)
    bid = s.bundle()
    # Never claimed it: Cedar now refuses this outright (403), before the old "not reserved" 409 could apply.
    assert api.call("confirmPickup", vol(1), {"bundleId": bid, "actualQty": 20}).status == 403
    ok(api.call("claim", vol(1), {"bundleId": bid}))
    assert api.call("confirmPickup", vol(1), {"bundleId": bid, "actualQty": 21}).status == 400
    ok(api.call("confirmPickup", s.op, {"bundleId": bid, "actualQty": 20}))
    assert bundle_item(bid)["status"] == "PICKED_UP"
