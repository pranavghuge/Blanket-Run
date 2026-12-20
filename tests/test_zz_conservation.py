"""B06: after the whole suite the live table balances, and drift injected in a scratch copy is detected.

File name sorts last on purpose: it audits everything the other tests wrote.
"""
import os

from backend import common
from backend.audit import load_items
from backend.conservation import check
from infra.schema import table_spec
from tests.helpers import Scenario, ok
from tests.client import vol

SCRATCH = "blanket-run-scratch"


def _copy_into_scratch(items):
    for item in items:
        pk, sk = f"{item['entity']}#{item['id']}", "META"
        common.client().put_item(TableName=SCRATCH, Item=common.ser(
            {**item, "pk": item.get("pk", pk), "sk": item.get("sk", sk)}))


def test_b06_whole_live_table_balances_after_the_suite(api):
    report = check(load_items())
    assert report["ok"], report["problems"][:10]
    assert len(report["lots"]) > 5 and len(report["bundles"]) > 20


def test_b06_drift_injected_in_a_scratch_copy_is_detected_and_the_live_table_is_untouched(api):
    s = Scenario(api, lot_qty=40, req_qty=40)
    s.picked(vol(1), actual=18)
    s.bundle(10)
    live_items = load_items(s.point, s.shelter)
    assert check(live_items)["ok"]

    live_table = common.table_name()
    common.client().create_table(**table_spec(SCRATCH))
    common.client().get_waiter("table_exists").wait(TableName=SCRATCH)  # real services create tables asynchronously
    os.environ["TABLE_NAME"] = SCRATCH
    try:
        _copy_into_scratch(live_items)
        scratch_items = load_items(s.point, s.shelter)
        assert check(scratch_items)["ok"], "a faithful copy must be clean"
        common.client().update_item(
            TableName=SCRATCH, Key={"pk": {"S": f"POINT#{s.point}"}, "sk": {"S": f"LOT#{s.lot}"}},
            UpdateExpression="SET #u = #u + :one", ExpressionAttributeNames={"#u": "unbundled"},
            ExpressionAttributeValues={":one": {"N": "1"}})
        report = check(load_items(s.point, s.shelter))
    finally:
        os.environ["TABLE_NAME"] = live_table
        common.client().delete_table(TableName=SCRATCH)
    assert not report["ok"]
    bad = [row for row in report["lots"] if not row["ok"]]
    assert [(row["lotId"], row["drift"]) for row in bad] == [(s.lot, 1)]
    assert check(load_items(s.point, s.shelter))["ok"], "the live table must be unchanged"
