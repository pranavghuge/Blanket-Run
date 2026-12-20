"""Database contract: the exact DynamoDB operations Blanket Run depends on.

Runs on whichever DynamoDB API the session uses (Moto by default; a local ExtendDB endpoint with
BR_ENDPOINT). Each test uses unique keys. This shows API compatibility for the cases below. It does NOT
show that a local emulator reproduces managed DynamoDB's isolation or contention behaviour.
"""
import time
import uuid

import pytest

from backend import common
from backend.common import TxCancelled, get, query, query_discovery, t_put, t_update, transact

pytestmark = pytest.mark.skipif(bool(common.os.environ.get("BR_API_URL")), reason="needs direct table access")


def pk():
    return f"CONTRACT#{uuid.uuid4().hex[:12]}"


def test_conditional_put_refuses_an_existing_item_and_reports_a_condition_failure():
    key = pk()
    transact([t_put({"pk": key, "sk": "META", "n": 1}, "attribute_not_exists(#pk)")])
    with pytest.raises(TxCancelled) as err:
        transact([t_put({"pk": key, "sk": "META", "n": 2}, "attribute_not_exists(#pk)")])
    assert any(r.get("Code") == "ConditionalCheckFailed" for r in err.value.reasons)
    assert get(key, "META")["n"] == 1


def test_update_arithmetic_with_a_guard_condition():
    key = pk()
    transact([t_put({"pk": key, "sk": "LOT", "unbundled": 10, "received": 10})])
    transact([t_update(key, "LOT", "SET #unbundled = #unbundled - :q", "#unbundled >= :q", q=4)])
    assert get(key, "LOT")["unbundled"] == 6
    with pytest.raises(TxCancelled):
        transact([t_update(key, "LOT", "SET #unbundled = #unbundled - :q", "#unbundled >= :q", q=7)])
    assert get(key, "LOT")["unbundled"] == 6


def test_a_failed_condition_rolls_back_every_other_action_in_the_transaction():
    key = pk()
    transact([t_put({"pk": key, "sk": "A", "n": 1}), t_put({"pk": key, "sk": "B", "n": 1})])
    with pytest.raises(TxCancelled):
        transact([t_update(key, "A", "SET #n = #n + :one", None, one=1),
                  t_update(key, "B", "SET #n = #n + :one", "#n = :never", one=1, never=99),
                  t_put({"pk": key, "sk": "C", "n": 1})])
    assert get(key, "A")["n"] == 1 and get(key, "B")["n"] == 1 and get(key, "C") is None


def test_update_set_remove_and_if_not_exists_and_version_guard():
    key = pk()
    transact([t_put({"pk": key, "sk": "META", "status": "AVAILABLE", "version": 1, "gsi1pk": "AVAIL", "gsi1sk": "x"})])
    transact([t_update(key, "META", "SET #status = :r, #version = #version + :one REMOVE #gsi1pk, #gsi1sk",
                       "#status = :a AND #version = :v", r="RESERVED", a="AVAILABLE", one=1, v=1)])
    item = get(key, "META")
    assert item["status"] == "RESERVED" and item["version"] == 2 and "gsi1pk" not in item
    with pytest.raises(TxCancelled):  # stale version loses
        transact([t_update(key, "META", "SET #status = :r", "#status = :a AND #version = :v",
                           r="X", a="AVAILABLE", v=1)])
    transact([t_update(key, "META", "SET #first = if_not_exists(#first, :one)", None, one=5)])
    transact([t_update(key, "META", "SET #first = if_not_exists(#first, :one)", None, one=9)])
    assert get(key, "META")["first"] == 5


def test_query_by_partition_and_sort_key_prefix_is_consistent_and_ordered():
    key = pk()
    transact([t_put({"pk": key, "sk": f"EVT#{i:03d}"}) for i in (3, 1, 2)] + [t_put({"pk": key, "sk": "META"})])
    assert [r["sk"] for r in query(key, "EVT#")] == ["EVT#001", "EVT#002", "EVT#003"]
    assert len(query(key)) == 4


def test_the_sparse_index_lists_items_while_they_carry_its_keys_and_drops_them_after():
    tag = f"AVAIL-{uuid.uuid4().hex[:8]}"
    key = pk()
    transact([t_put({"pk": key, "sk": "META", "gsi1pk": tag, "gsi1sk": "a"})])

    def listed():
        for _ in range(40):  # an index may lag the table briefly: discovery reads are never authoritative
            rows = query_discovery(tag)
            if rows:
                return rows
            time.sleep(0.1)
        return []

    assert [r["pk"] for r in listed()] == [key]
    transact([t_update(key, "META", "REMOVE #gsi1pk, #gsi1sk")])
    for _ in range(40):
        if not query_discovery(tag):
            break
        time.sleep(0.1)
    assert query_discovery(tag) == []


def test_two_identical_condition_puts_in_parallel_leave_exactly_one_item():
    from concurrent.futures import ThreadPoolExecutor

    key = pk()

    def attempt(n):
        try:
            transact([t_put({"pk": key, "sk": "ONLY", "writer": n}, "attribute_not_exists(#pk)")])
            return "won"
        except TxCancelled:
            return "lost"

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(attempt, range(8)))
    assert outcomes.count("won") == 1 and outcomes.count("lost") == 7
