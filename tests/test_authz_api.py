"""Cedar authorization through the real request path (handler -> identity -> Cedar -> business logic -> DynamoDB)."""
import json
import time

import pytest

from backend import authz, identity
from tests.client import CO, actor, operator_actor, shelter_actor, token_for, vol
from tests.helpers import Scenario, bundle_item, ok, snapshot


def header(api):
    return api.last_headers.get("x-authz", "")


# ---------------------------------------------------------------- the four demonstration decisions
def test_coordinator_allocation_is_permitted_by_cedar(api):
    s = Scenario(api, lot_qty=40, req_qty=40)
    resp = s.allocate(10)
    assert resp.status == 201, resp.body
    assert header(api).startswith("Cedar Allow") and "coordinator-platform-actions" in header(api)


def test_volunteer_is_denied_allocation_and_nothing_changes(api):
    s = Scenario(api, lot_qty=40, req_qty=40)
    snap = snapshot(scenario=s)
    payload = {"pointId": s.point, "lotId": s.lot, "shelterId": s.shelter, "requestId": s.req, "quantity": 10}
    resp = api.call("allocate", vol(1), payload)
    assert resp.status == 403 and resp.body["error"] == "FORBIDDEN"
    assert header(api).startswith("Cedar Deny") and "forbid-privileged-actions-unless-coordinator" in header(api)
    assert snapshot(scenario=s) == snap


def test_volunteer_claims_an_available_bundle_and_releases_only_their_own_claim(api):
    s = Scenario(api)
    bid = s.bundle()
    ok(api.call("claim", vol(1), {"bundleId": bid}))
    assert header(api).startswith("Cedar Allow")
    held = snapshot(bid, scenario=s)
    stranger = api.call("release", vol(2), {"bundleId": bid})          # not theirs
    assert stranger.status == 403 and header(api).startswith("Cedar Deny")
    assert snapshot(bid, scenario=s) == held
    ok(api.call("release", vol(1), {"bundleId": bid}))                  # theirs
    assert bundle_item(bid)["status"] == "AVAILABLE"


# ---------------------------------------------------------------- ownership comes from the stored record
def test_collection_point_staff_can_change_only_their_own_points_stock(api):
    mine, other = Scenario(api, lot_qty=20, req_qty=0), Scenario(api, lot_qty=20, req_qty=0)
    new_lot = {"pointId": mine.point, "lotId": "Lnew1", "category": "BLANKET", "grade": "A", "quantity": 5}
    assert api.call("receive", mine.op, new_lot).status == 201
    assert header(api).startswith("Cedar Allow")
    before = snapshot(scenario=other)
    foreign = {"pointId": other.point, "lotId": other.lot}
    attempts = [
        api.call("receive", mine.op, {**foreign, "category": "BLANKET", "grade": "A", "quantity": 5}),
        api.call("quarantine", mine.op, {**foreign, "quantity": 2, "reason": "WET"}),
        api.call("adjust", mine.op, {**foreign, "delta": -1, "reason": "recount"}),
        api.call("stock", mine.op, {"pointId": other.point}),
    ]
    assert [r.status for r in attempts] == [403] * 4
    assert snapshot(scenario=other) == before


def test_shelter_can_edit_only_its_own_request(api):
    mine, other = Scenario(api, lot_qty=0, req_qty=20), Scenario(api, lot_qty=0, req_qty=20)
    edit = {"shelterId": mine.shelter, "requestId": mine.req, "version": 1, "quantity": 25, "reason": "more people"}
    assert api.call("editRequest", mine.sh, edit).status == 200
    before = snapshot(scenario=other)
    attempts = [
        api.call("editRequest", mine.sh, {**edit, "shelterId": other.shelter, "requestId": other.req}),
        api.call("shelterView", mine.sh, {"shelterId": other.shelter}),
        api.call("createRequest", mine.sh, {"shelterId": other.shelter, "requestId": "Rx1", "category": "BLANKET",
                                            "quantity": 3, "urgency": "URGENT", "neededBy": "2026-12-21"}),
    ]
    assert [r.status for r in attempts] == [403] * 3
    assert snapshot(scenario=other) == before


def test_shelter_cannot_confirm_a_delivery_to_another_shelter(api):
    s = Scenario(api)
    other = Scenario(api, lot_qty=0, req_qty=0)
    bid = s.picked(vol(1))
    before = snapshot(bid, scenario=s)
    resp = api.call("confirmDelivery", other.sh, {"bundleId": bid, "delivered": 20, "rejected": 0})
    assert resp.status == 403 and snapshot(bid, scenario=s) == before


def test_a_volunteer_cannot_move_another_volunteers_goods(api):
    s = Scenario(api)
    bid = s.picked(vol(1))
    before = snapshot(bid, scenario=s)
    for action, payload in (("cannotContinue", {"reason": "x"}), ("confirmDelivery", {"delivered": 20, "rejected": 0})):
        assert api.call(action, vol(2), {"bundleId": bid, **payload}).status == 403
    assert snapshot(bid, scenario=s) == before


def test_ownership_claimed_in_the_request_body_is_ignored(api):
    s = Scenario(api)
    bid = s.reserved(vol(1))
    before = snapshot(bid, scenario=s)
    forged = {"bundleId": bid, "reservedBy": "V2", "holder": "V2", "claimants": ["V2"], "volunteerId": "V2",
              "reason": "mine"}
    assert api.call("release", vol(2), forged).status == 403
    assert snapshot(bid, scenario=s) == before


# ---------------------------------------------------------------- identity cannot be spoofed
def raw(api, body, token=None):
    return api.send_raw(body, token=token)


def test_a_request_without_a_valid_session_is_401(api):
    s = Scenario(api)
    bid = s.bundle()
    body = {"action": "claim", "payload": {"bundleId": bid}, "idempotencyKey": "key-no-session"}
    valid = token_for(vol(1))
    expired = identity.mint(vol(1), ttl=1, now=int(time.time()) - 100)[0]
    for token in (None, "garbage", valid[:-3] + "xyz", expired):
        assert raw(api, body, token=token).status == 401
    assert bundle_item(bid)["status"] == "AVAILABLE"


def test_a_forged_coordinator_role_in_the_body_changes_nothing(api):
    s = Scenario(api, lot_qty=40, req_qty=40)
    snap = snapshot(scenario=s)
    body = {"action": "allocate", "idempotencyKey": "key-forged-role-1",
            "actor": {"id": "CO-1", "role": "COORDINATOR"}, "role": "COORDINATOR",
            "payload": {"pointId": s.point, "lotId": s.lot, "shelterId": s.shelter, "requestId": s.req, "quantity": 5}}
    assert raw(api, body, token=token_for(vol(1))).status == 403
    assert snapshot(scenario=s) == snap


def test_a_session_for_an_unknown_role_is_not_a_principal(api):
    body = {"action": "directory"}
    assert raw(api, body, token=token_for(actor("X1", "ADMIN"))).status == 401


def test_a_collection_point_session_without_a_point_is_denied_by_cedar(api):
    s = Scenario(api, lot_qty=10, req_qty=0)
    unscoped = actor("OP-none", "OPERATOR")
    assert api.call("stock", unscoped, {"pointId": s.point}).status == 403


# ---------------------------------------------------------------- missing, malformed, failing
def test_missing_resources_are_denied_unless_the_role_needs_no_ownership(api):
    s = Scenario(api)
    assert api.call("release", vol(1), {"bundleId": "Bdoesnotexist"}).status == 403
    assert api.call("claim", vol(1), {"bundleId": "Bdoesnotexist"}).status == 404   # claiming needs no ownership
    assert api.call("editRequest", s.sh, {"shelterId": s.shelter, "requestId": "Rmissing", "version": 1,
                                          "quantity": 1}).status == 403
    assert api.call("quarantine", s.op, {"pointId": s.point, "lotId": "Lmissing", "quantity": 1,
                                         "reason": "WET"}).status == 403


@pytest.mark.parametrize("payload", [{}, {"bundleId": ""}, {"bundleId": "../etc/passwd"}, {"bundleId": ["B1"]},
                                     {"bundleId": 7}, {"bundleId": "x" * 80}])
def test_a_malformed_resource_id_is_400_before_any_decision(api, payload):
    assert api.call("release", vol(1), payload).status == 400


def test_a_policy_engine_failure_denies_everything(api):
    s = Scenario(api, lot_qty=40, req_qty=40)
    snap = snapshot(scenario=s)

    class Broken:
        def decide(self, *args, **kwargs):
            raise RuntimeError("engine exploded")

    authz.set_authorizer(Broken())
    try:
        assert s.allocate(5).status == 403
        assert api.call("directory", CO).status == 403
    finally:
        authz.set_authorizer(None)
    assert snapshot(scenario=s) == snap
    assert s.allocate(5).status == 201          # and recovers when the real policies are back


# ---------------------------------------------------------------- the login action end to end (local only)
@pytest.fixture
def login_env(tmp_path, monkeypatch, api):
    if api.url:
        pytest.skip("login accounts are configured on the local process only")
    rows = [{"id": "V9", "role": "VOLUNTEER", "name": "Volunteer 9", "scope": None,
             "codeMac": identity.code_mac("login-test-code-9")}]
    path = tmp_path / "accounts.json"
    path.write_text(json.dumps(rows), encoding="utf-8")
    monkeypatch.setenv("BR_DEMO_ACCOUNTS_FILE", str(path))
    identity.THROTTLE = identity.LoginThrottle()
    return api


def test_login_gives_a_session_that_cedar_then_uses(login_env, capfd):
    api = login_env
    bad = api.send_raw({"action": "login", "code": "not-the-code-xyz"})
    assert bad.status == 401
    good = api.send_raw({"action": "login", "code": "login-test-code-9"})
    assert good.status == 200 and good.body["principal"]["id"] == "V9"
    token = good.body["token"]
    assert api.send_raw({"action": "directory"}, token=token).status == 200          # allowed
    assert api.send_raw({"action": "stock", "payload": {"pointId": "CP"}}, token=token).status == 403   # denied
    logs = capfd.readouterr().out
    assert "not-the-code-xyz" not in logs and "login-test-code-9" not in logs and token not in logs
    assert "LOGIN_OK" in logs and "LOGIN_FAILED" in logs and "AUTHZ_DENY" in logs
