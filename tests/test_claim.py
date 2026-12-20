"""R5, R7: one winner among concurrent claims, replays create nothing, stale lists lose safely."""
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from tests.client import CO, vol
from tests.helpers import Scenario, bundle_item, items_of, ok, snapshot


def test_ping(api):
    resp = api.send_raw({"action": "ping"})
    assert resp.status == 200 and resp["ok"] is True


def test_c01_one_volunteer_claims_one_available_bundle(api):
    s = Scenario(api)
    bid = s.bundle(20)
    before = bundle_item(bid)
    assert before["status"] == "AVAILABLE" and before["version"] == 1 and before["gsi1pk"] == "AVAIL"

    body = ok(api.call("claim", vol(1), {"bundleId": bid}, key="c01-claim-key"))

    after = bundle_item(bid)
    assert after["status"] == "RESERVED" and after["reservedBy"] == "V1" and after["version"] == 2
    assert "gsi1pk" not in after and after["reservedUntil"] == body["reservedUntil"]
    reservations = items_of(bid, "RES#")
    assert [r["status"] for r in reservations] == ["ACTIVE"]
    assert len([e for e in items_of(bid, "EVT#") if e["type"] == "CLAIM"]) == 1
    s.assert_conserved()


def _race(api, bundle_id, n=20):
    def one(i):
        return api.call("claim", vol(i), {"bundleId": bundle_id}, key=f"race-{uuid.uuid4().hex}", retry=True)

    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(one, range(1, n + 1)))


def test_e01_twenty_concurrent_claims_exactly_one_wins(api, race_runs):
    s = Scenario(api, lot_qty=20 * race_runs, req_qty=20 * race_runs)
    for _ in range(race_runs):
        bid = s.bundle(20)
        results = _race(api, bid)
        wins = [r for r in results if r.status == 200]
        losses = [r for r in results if r.status == 409]
        assert (len(wins), len(losses)) == (1, 19), [r.status for r in results]
        assert all(r.body["current"]["status"] == "RESERVED" for r in losses)
        assert all(r.body["current"]["heldByYou"] is False for r in losses)
        stored = bundle_item(bid)
        assert stored["status"] == "RESERVED" and stored["version"] == 2
        assert len([r for r in items_of(bid, "RES#") if r["status"] == "ACTIVE"]) == 1
        assert len([e for e in items_of(bid, "EVT#") if e["type"] == "CLAIM"]) == 1
        winner = [i for i, r in enumerate(results, 1) if r.status == 200][0]
        assert stored["reservedBy"] == f"V{winner}"
    s.assert_conserved()


def test_e03_same_key_repeated_creates_nothing_new(api):
    s = Scenario(api)
    bid = s.bundle()
    first = ok(api.call("claim", vol(1), {"bundleId": bid}, key="e03-same-key-1"))
    snap = snapshot(bid)
    for _ in range(5):
        again = api.call("claim", vol(1), {"bundleId": bid}, key="e03-same-key-1")
        assert again.status == 200 and again["replay"] is True
        assert again["bundle"] == first["bundle"] and again["reservedUntil"] == first["reservedUntil"]
    assert snapshot(bid) == snap
    assert bundle_item(bid)["version"] == 2


def test_e03_parallel_duplicates_of_one_request_create_one_reservation(api):
    s = Scenario(api)
    bid = s.bundle()

    def one(_):
        return api.call("claim", vol(1), {"bundleId": bid}, key="e03-parallel-dup")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(one, range(8)))
    assert all(r.status == 200 for r in results)
    assert len(items_of(bid, "RES#")) == 1 and bundle_item(bid)["version"] == 2


def test_e04_a_different_key_cannot_bypass_availability(api):
    s = Scenario(api)
    bid = s.reserved(vol(1))
    snap = snapshot(bid)
    other = api.call("claim", vol(2), {"bundleId": bid})
    assert other.status == 409 and other["error"] == "BUNDLE_TAKEN"
    again = api.call("claim", vol(1), {"bundleId": bid})
    assert again.status == 409 and again["error"] == "ALREADY_HELD"
    assert snapshot(bid) == snap


def test_e15_stale_discovery_list_loses_safely(api):
    s = Scenario(api)
    bid = s.bundle()
    listing = api.call("openBundles", vol(2))  # discovery only: the index may lag, so content is not asserted
    assert listing.status == 200 and "asOf" in listing.body
    ok(api.call("claim", vol(1), {"bundleId": bid}))
    late = api.call("claim", vol(2), {"bundleId": bid})
    assert late.status == 409 and late["current"]["status"] == "RESERVED"
    assert bundle_item(bid)["reservedBy"] == "V1"


def test_e19_same_key_different_payload_is_rejected(api):
    s = Scenario(api)
    first, second = s.bundle(), s.bundle()
    ok(api.call("claim", vol(1), {"bundleId": first}, key="e19-reused-key"))
    snap = snapshot(second)
    resp = api.call("claim", vol(1), {"bundleId": second}, key="e19-reused-key")
    assert resp.status == 422 and resp["error"] == "IDEMPOTENCY_KEY_REUSED"
    assert snapshot(second) == snap and bundle_item(second)["status"] == "AVAILABLE"


def test_claim_removes_bundle_from_discovery_index_on_base_item(api):
    s = Scenario(api)
    bid = s.bundle()
    assert bundle_item(bid)["gsi1pk"] == "AVAIL"
    ok(api.call("claim", vol(1), {"bundleId": bid}))
    assert "gsi1pk" not in bundle_item(bid)


def test_exact_addresses_only_after_claim(api):
    s = Scenario(api)
    bid = s.bundle()
    before = api.call("bundle", vol(1), {"bundleId": bid})["bundle"]
    assert "toAddress" not in before and before["toName"].startswith("Shelter")
    claimed = ok(api.call("claim", vol(1), {"bundleId": bid}))["bundle"]
    assert claimed["toAddress"] == "9 Haven Street" and claimed["fromAddress"] == "1 Depot Road"
    assert "toAddress" not in api.call("bundle", vol(2), {"bundleId": bid})["bundle"]


def test_e17_lapsed_lease_can_be_taken_over_and_old_holder_loses(api):
    s = Scenario(api)
    bid = s.reserved(vol(1), lease=5)
    time.sleep(6)
    taken = ok(api.call("claim", vol(2), {"bundleId": bid}))
    assert taken["bundle"]["status"] == "RESERVED" and bundle_item(bid)["reservedBy"] == "V2"
    statuses = sorted(r["status"] for r in items_of(bid, "RES#"))
    assert statuses == ["ACTIVE", "RELEASED"]
    late = api.call("confirmPickup", vol(1), {"bundleId": bid, "actualQty": 20})
    assert late.status == 409 and late["error"] == "TAKEN_OVER"
    assert bundle_item(bid)["status"] == "RESERVED"


def test_e17_lapsed_lease_without_takeover_still_allows_pickup(api):
    s = Scenario(api)
    bid = s.reserved(vol(1), lease=5)
    time.sleep(6)
    ok(api.call("confirmPickup", vol(1), {"bundleId": bid, "actualQty": 20}))
    assert bundle_item(bid)["status"] == "PICKED_UP"


def test_claim_of_unknown_bundle_is_404(api):
    assert api.call("claim", vol(1), {"bundleId": "Bdoesnotexist"}).status == 404


def test_coordinator_cannot_claim(api):
    assert api.call("claim", CO, {"bundleId": "Bx"}).status == 403
