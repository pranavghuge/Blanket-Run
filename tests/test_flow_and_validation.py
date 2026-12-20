"""C02 full journey with conservation after every step, and input validation at the boundary."""
from tests.client import CO, OP, vol
from tests.helpers import Scenario, bundle_item, ok, snapshot, uid


def test_c02_donation_to_shelter_confirmed_delivery(api):
    s = Scenario(api, lot_qty=0, req_qty=0)
    base = {"pointId": s.point, "lotId": s.lot}
    ok(api.call("receive", OP, {**base, "category": "BLANKET", "grade": "A", "quantity": 50}))
    s.assert_conserved()
    ok(api.call("quarantine", OP, {**base, "quantity": 2, "reason": "WET"}))
    s.assert_conserved()
    ok(api.call("createRequest", s.sh, {"shelterId": s.shelter, "requestId": s.req, "category": "BLANKET",
                                        "quantity": 30, "urgency": "URGENT", "neededBy": "2026-12-21"}))
    s.assert_conserved()
    first, second = s.bundle(20), s.bundle(10)
    lot = s.lot_item()
    assert (lot["received"], lot["quarantined"], lot["unbundled"]) == (50, 2, 18)
    s.assert_conserved()
    ok(api.call("claim", vol(1), {"bundleId": first}))
    ok(api.call("claim", vol(2), {"bundleId": second}))
    s.assert_conserved()
    ok(api.call("confirmPickup", vol(1), {"bundleId": first, "actualQty": 20}))
    ok(api.call("confirmPickup", vol(2), {"bundleId": second, "actualQty": 10}))
    s.assert_conserved()
    ok(api.call("confirmDelivery", s.sh, {"bundleId": first, "delivered": 20}))
    s.assert_conserved()
    ok(api.call("confirmDelivery", s.sh, {"bundleId": second, "delivered": 10}))
    s.assert_conserved()
    req = s.req_item()
    assert (req["qtyDelivered"], req["outstanding"], req["qtyCommitted"], req["status"]) == (30, 0, 30, "FULFILLED")
    assert "gsi1pk" not in req
    assert {bundle_item(first)["status"], bundle_item(second)["status"]} == {"DELIVERED"}
    trace = ok(api.call("trace", CO, {"bundleId": first}))["items"]
    kinds = [row["type"] for row in trace if row["entity"] == "EVT"]
    assert kinds == ["ALLOCATE", "CLAIM", "PICKUP", "DELIVER"]
    assert all(row["actor"] and row["at"] for row in trace if row["entity"] == "EVT")


def test_rejected_units_reopen_a_fulfilled_request(api):
    s = Scenario(api, lot_qty=40, req_qty=20)
    bid = s.picked(vol(1))
    ok(api.call("confirmDelivery", s.sh, {"bundleId": bid, "delivered": 20}))
    assert s.req_item()["status"] == "FULFILLED"
    s2 = Scenario(api, lot_qty=40, req_qty=20)
    bid2 = s2.picked(vol(2))
    ok(api.call("confirmDelivery", s2.sh, {"bundleId": bid2, "delivered": 15, "rejected": 5}))
    assert s2.req_item()["status"] == "OPEN" and s2.req_item()["outstanding"] == 5
    s2.assert_conserved()


def test_t_valid_bad_input_is_refused_and_writes_nothing(api):
    s = Scenario(api, lot_qty=10, req_qty=10)
    snap = snapshot(scenario=s)
    bad = [
        api.call("receive", OP, {"pointId": "../etc", "lotId": "L", "category": "BLANKET", "grade": "A",
                                 "quantity": 1}),
        api.call("receive", OP, {"pointId": s.point, "lotId": s.lot, "category": "BLANKET", "grade": "A",
                                 "quantity": -5}),
        api.call("receive", OP, {"pointId": s.point, "lotId": s.lot, "category": "SOCKS", "grade": "A",
                                 "quantity": 5}),
        api.call("receive", OP, {"pointId": s.point, "lotId": s.lot, "category": "BLANKET", "grade": "A",
                                 "quantity": True}),
        api.call("claim", vol(1), {"bundleId": ""}),
        api.send_raw({"action": "launchRockets", "actor": {"id": "V1", "role": "VOLUNTEER"}}),
        api.send_raw({"action": "claim", "actor": {"id": "V1", "role": "ADMIN"}, "payload": {}}),
        api.send_raw({"action": "claim", "actor": {"id": "V1", "role": "VOLUNTEER"}, "payload": {"bundleId": "B1"}}),
        api.send_raw({"action": "receive", "actor": OP, "idempotencyKey": "valid-key-0001",
                      "payload": {"pointId": s.point, "lotId": s.lot, "category": "BLANKET", "grade": "A",
                                  "quantity": 1, "padding": "x" * 20000}}),
    ]
    assert [r.status for r in bad] == [400] * 9
    assert snapshot(scenario=s) == snap


def test_reads_work_for_every_role(api):
    s = Scenario(api, lot_qty=20, req_qty=20)
    directory = ok(api.call("directory", vol(1)))
    assert s.point in {p["id"] for p in directory["points"]} and s.shelter in {x["id"] for x in directory["shelters"]}
    view = ok(api.call("shelterView", s.sh, {"shelterId": s.shelter}))
    assert view["requests"][0]["outstanding"] == 20 and view["incoming"] == []
    assert api.call("shelterView", vol(1), {"shelterId": s.shelter}).status == 403
    assert api.call("shelterView", shelter_for("other"), {"shelterId": s.shelter}).status == 403
    bid = s.reserved(vol(7))
    run = ok(api.call("myRun", vol(7)))
    assert [b["id"] for b in run["bundles"]] == [bid] and run["bundles"][0]["toAddress"]
    assert ok(api.call("conservation", CO, {"pointId": s.point, "shelterId": s.shelter}))["ok"] is True
    assert api.call("conservation", vol(1)).status == 403


def shelter_for(name):
    from tests.client import shelter_actor

    return shelter_actor(name + uid(""))
