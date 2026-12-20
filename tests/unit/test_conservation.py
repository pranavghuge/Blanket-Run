"""I11: the worked example from research section 6.3 balances, and injected drift is detected."""
import copy

from backend.conservation import check


def lot(**kw):
    base = {"entity": "LOT", "id": "L1", "pointId": "P", "received": 100, "unbundled": 32, "quarantined": 8,
            "missing": 0}
    return {**base, **kw}


def bundle(bid, status, qty=20, **kw):
    base = {"entity": "BUNDLE", "id": bid, "lotId": "L1", "pointId": "P", "requestId": "R1", "qty": qty,
            "status": status}
    return {**base, **kw}


def worked_example():
    """Research 6.3: receive 100, quarantine 8, three bundles of 20 -> unbundled 32."""
    return [
        lot(received=100, unbundled=32, quarantined=8, missing=2),
        bundle("B1", "RESERVED"),
        bundle("B2", "PICKED_UP", qtyPickedUp=18, qtyMissing=2),
        bundle("B3", "DELIVERED", qtyPickedUp=20, qtyMissing=0, qtyDelivered=17, qtyRejected=3, qtyUnaccounted=0),
    ]


def test_the_research_worked_example_balances_to_exactly_100():
    report = check(worked_example())
    row = report["lots"][0]
    assert (row["received"], row["accountedFor"], row["drift"]) == (100, 100, 0)
    assert report["ok"], report["problems"]


def test_a_balanced_lot_reports_no_drift():
    items = [lot(received=60, unbundled=32, quarantined=8, missing=2), bundle("B1", "RESERVED"),
             bundle("B2", "PICKED_UP", qty=20, qtyPickedUp=18, qtyMissing=2)]
    # 32 + 8 + 2 + 20 + (20 - 2) = 80, so received must be 80
    items[0]["received"] = 80
    report = check(items)
    assert report["lots"][0]["drift"] == 0 and report["lots"][0]["ok"] and report["ok"]


def test_b06_injected_drift_of_one_is_reported_on_the_right_lot():
    items = [lot(received=80, unbundled=32, quarantined=8, missing=2), bundle("B1", "RESERVED"),
             bundle("B2", "PICKED_UP", qty=20, qtyPickedUp=18, qtyMissing=2)]
    assert check(items)["ok"]
    drifted = copy.deepcopy(items)
    drifted[0]["unbundled"] += 1
    report = check(drifted)
    assert not report["ok"]
    assert report["lots"][0]["lotId"] == "L1" and report["lots"][0]["drift"] == 1
    assert "lot L1: drift 1" in report["problems"][0]


def test_cancelled_bundles_do_not_count_and_negative_counters_fail():
    items = [lot(received=40, unbundled=40, quarantined=0, missing=0), bundle("B1", "CANCELLED")]
    assert check(items)["ok"]
    items[0]["quarantined"] = -1
    items[0]["unbundled"] = 41
    assert not check(items)["ok"]


def test_bundle_and_request_identities():
    req = {"entity": "REQ", "id": "R1", "qtyRequested": 30, "outstanding": 13, "qtyCommitted": 17, "qtyDelivered": 0}
    items = [lot(received=80, unbundled=60, quarantined=0, missing=3, ),
             bundle("B1", "PICKED_UP", qty=20, qtyPickedUp=17, qtyMissing=3), req]
    items[0]["received"] = 60 + 3 + 17
    assert check(items)["ok"]
    broken = copy.deepcopy(items)
    broken[2]["outstanding"] = 12
    report = check(broken)
    assert not report["ok"] and any("requested != outstanding + committed" in p for p in report["problems"])
    broken = copy.deepcopy(items)
    broken[1]["qtyMissing"] = 1
    assert any("qty != picked up + missing" in p for p in check(broken)["problems"])
