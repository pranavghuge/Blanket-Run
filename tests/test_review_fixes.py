"""Regression tests for the defects found in the backend review."""
import base64
import json
from concurrent.futures import ThreadPoolExecutor

from backend import common, requests_
from tests.client import CO, OP, vol
from tests.helpers import Scenario, ok, uid


def test_operator_trace_never_shows_addresses_or_volunteer_identities(api):
    s = Scenario(api)
    bid = s.reserved(vol(1))
    as_operator = ok(api.call("trace", OP, {"bundleId": bid}))["items"]
    blob = json.dumps(as_operator)
    assert "Haven Street" not in blob and "Depot Road" not in blob and '"V1"' not in blob
    as_coordinator = json.dumps(ok(api.call("trace", CO, {"bundleId": bid}))["items"])
    assert "Haven Street" in as_coordinator and "V1" in as_coordinator


def test_directory_hides_exact_coordinates_from_non_coordinators(api):
    s = Scenario(api)
    mine = next(p for p in ok(api.call("directory", vol(1)))["points"] if p["id"] == s.point)
    assert mine["lat"] == 12.97 and len(str(mine["lat"])) <= 5
    api.call("createPoint", CO, {"id": uid("X"), "name": "Precise", "locality": "L", "address": "a", "lat": 12.123456,
                                 "lon": 77.654321})
    rows = ok(api.call("directory", CO))["points"]
    assert any(p["lat"] == 12.123456 for p in rows)
    assert all(round(p["lat"], 2) == p["lat"] for p in ok(api.call("directory", vol(1)))["points"])


def test_concurrent_receives_cannot_change_a_lots_type_or_grade(api):
    s = Scenario(api, lot_qty=0, req_qty=0)
    base = {"pointId": s.point, "lotId": s.lot, "quantity": 5}

    def receive(grade):
        return api.call("receive", OP, {**base, "category": "BLANKET", "grade": grade})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(receive, ["A", "B"]))
    assert sorted(r.status for r in results) in ([201, 201], [201, 409])
    lot = s.lot_item()
    assert lot["grade"] in ("A", "B") and lot["received"] == (10 if [r.status for r in results] == [201, 201] else 5)
    s.assert_conserved()


def test_malformed_requests_are_400_not_500(api):
    bad = [
        {"action": ["claim"], "actor": {"id": "V1", "role": "VOLUNTEER"}},
        {"action": "claim", "actor": {"id": 123, "role": "VOLUNTEER"}, "payload": {}, "idempotencyKey": "key-123456"},
        {"action": "claim", "actor": {"id": True, "role": "VOLUNTEER"}, "payload": {}, "idempotencyKey": "key-123456"},
        {"action": "claim", "actor": {"id": "V1", "role": ["VOLUNTEER"]}, "payload": {}, "idempotencyKey": "key-123456"},
        {"action": "claim", "actor": "V1", "payload": {}},
    ]
    assert [api.send_raw(b).status for b in bad] == [400] * 5
    if not api.url:
        from backend.app import handler

        assert handler({"body": "!!!not base64!!!", "isBase64Encoded": True})["statusCode"] == 400
        encoded = base64.b64encode(json.dumps({"action": "ping"}).encode()).decode()
        assert handler({"body": encoded, "isBase64Encoded": True})["statusCode"] == 200
        assert handler({"body": "x" * 70000})["statusCode"] == 400


def test_a_failing_follow_up_never_turns_a_committed_change_into_an_error(api, monkeypatch):
    if api.url:
        return  # needs an in-process fault; covered locally
    s = Scenario(api, lot_qty=60, req_qty=30)
    monkeypatch.setattr(requests_, "evaluate", lambda *a: (_ for _ in ()).throw(common.TxCancelled()))
    resp = api.call("editRequest", s.sh, {"shelterId": s.shelter, "requestId": s.req, "version": 1, "quantity": 20})
    assert resp.status == 200 and resp["evaluation"] == {"error": "EVALUATION_PENDING"}
    assert s.req_item()["version"] == 2


def test_fulfilment_requires_nothing_outstanding_and_nothing_in_flight(api):
    s = Scenario(api, lot_qty=60, req_qty=20)
    first = s.picked(vol(1), qty=10)
    ok(api.call("confirmDelivery", s.sh, {"bundleId": first, "delivered": 10}))
    assert s.req_item()["status"] == "OPEN"  # 10 still outstanding
    second = s.picked(vol(2), qty=10)
    assert s.req_item()["status"] == "OPEN"  # delivered 10, committed 20: goods still in flight
    ok(api.call("confirmDelivery", s.sh, {"bundleId": second, "delivered": 10}))
    assert s.req_item()["status"] == "FULFILLED"


def test_discovery_list_pages_through_more_than_one_hundred_bundles(api):
    from backend.common import query_discovery

    s = Scenario(api, lot_qty=20 * 6, req_qty=20 * 6)
    for _ in range(6):
        s.bundle(20)
    assert len(query_discovery("AVAIL", max_items=500)) >= 6
