"""Test session setup.

Local mode (default): an in-process DynamoDB emulator (moto) serves the real backend code.
Endpoint mode (BR_ENDPOINT set, e.g. a local ExtendDB dev server on 127.0.0.1): the same backend and tests
run over the network against that DynamoDB-compatible endpoint, on a dedicated throwaway table.
Deployed mode (BR_API_URL set): the same tests call the deployed API, and check the real
table with strongly consistent reads (BR_TABLE or TABLE_NAME names the table).

The local emulator is wrapped in one lock so each DynamoDB call is serialised, like the real
service's per-item serialisability. Local runs prove logic; only the deployed run proves atomicity.
"""
import os
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEPLOYED = bool(os.environ.get("BR_API_URL"))
ENDPOINT = os.environ.get("BR_ENDPOINT")
ENDPOINT_TABLE = os.environ.get("BR_TABLE", "blanket-run-it")
if ENDPOINT:
    if not ENDPOINT.startswith(("http://127.0.0.1:", "http://localhost:")):
        raise SystemExit("BR_ENDPOINT must be a loopback address: the dev database has no access control.")
    if ENDPOINT_TABLE == "blanket-run":
        raise SystemExit("Refusing to run tests on the demo table name. Use BR_TABLE=blanket-run-it.")
    os.environ.update(
        AWS_ENDPOINT_URL_DYNAMODB=ENDPOINT, TABLE_NAME=ENDPOINT_TABLE, AWS_DEFAULT_REGION="us-east-1",
        AWS_REGION="us-east-1",
        # The documented AWS example credential that ExtendDB's dev server seeds. Not a real secret.
        AWS_ACCESS_KEY_ID=os.environ.get("BR_ENDPOINT_KEY", "AKIAIOSFODNN7EXAMPLE"),
        AWS_SECRET_ACCESS_KEY=os.environ.get("BR_ENDPOINT_SECRET", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"),
    )
elif DEPLOYED:
    os.environ["TABLE_NAME"] = os.environ.get("BR_TABLE") or os.environ.get("TABLE_NAME", "blanket-run")
else:
    os.environ.update(
        AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="ap-south-1",
        AWS_REGION="ap-south-1", TABLE_NAME="blanket-run",
    )

os.environ.setdefault("BR_AUTH_SECRET", "unit-test-secret-not-a-real-credential")

from backend import common  # noqa: E402
from infra.schema import table_spec  # noqa: E402
from tests.client import Api  # noqa: E402


def _serialise_moto():
    from moto.dynamodb.models import DynamoDBBackend

    lock = threading.RLock()
    for name in ("put_item", "get_item", "update_item", "delete_item", "query", "scan",
                 "transact_write_items", "batch_write_item"):
        original = getattr(DynamoDBBackend, name, None)
        if original is None or getattr(original, "_serialised", False):
            continue

        def wrap(fn):
            def locked(self, *args, **kwargs):
                with lock:
                    return fn(self, *args, **kwargs)
            locked._serialised = True
            return locked

        setattr(DynamoDBBackend, name, wrap(original))


@pytest.fixture(scope="session", autouse=True)
def backend_table():
    if DEPLOYED:
        yield
        return
    if ENDPOINT:
        common.reset_client()
        client = common.client()
        try:
            client.delete_table(TableName=ENDPOINT_TABLE)
        except client.exceptions.ResourceNotFoundException:
            pass
        client.create_table(**table_spec(ENDPOINT_TABLE))
        client.get_waiter("table_exists").wait(TableName=ENDPOINT_TABLE)  # tables (and indexes) start CREATING
        yield
        client.delete_table(TableName=ENDPOINT_TABLE)
        common.reset_client()
        return
    from moto import mock_aws

    with mock_aws():
        _serialise_moto()
        common.reset_client()
        common.client().create_table(**table_spec(common.table_name()))
        yield
    common.reset_client()


@pytest.fixture(scope="session")
def api():
    return Api()


@pytest.fixture(scope="session")
def race_runs():
    return int(os.environ.get("BR_RACE_RUNS", "100" if DEPLOYED else "20"))
