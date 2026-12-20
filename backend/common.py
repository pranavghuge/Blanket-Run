"""Shared plumbing: DynamoDB access, errors, structured logs, idempotent transaction runner.

Every write goes through `run_write`. A write plan reads the base items it depends on
(strongly consistent), builds a list of conditional transaction items, and returns the
response it will give. `run_write` appends the idempotency record to the same
transaction, so a retry with the same key can never create a second effect.
"""
import hashlib
import json
import os
import random
import re
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

MAX_ATTEMPTS = 10
IDEM_TTL_SECONDS = 2 * 24 * 3600
NAMESPACE = uuid.UUID("6f0c2d3e-5b1a-4c77-9a10-0b1a2c3d4e5f")
RETRYABLE_CODES = {
    "TransactionCanceledException",
    "TransactionInProgressException",
    "ThrottlingException",
    "ProvisionedThroughputExceededException",
    "RequestLimitExceeded",
}

_serializer = TypeSerializer()
_deserializer = TypeDeserializer()
_client = None


class ApiError(Exception):
    """An expected, user-facing failure. `current` carries the authoritative state."""

    def __init__(self, status, code, message, current=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.current = current


class TxCancelled(Exception):
    def __init__(self, reasons=None):
        super().__init__("transaction cancelled")
        self.reasons = reasons or []


def table_name():
    return os.environ.get("TABLE_NAME", "blanket-run")


def client():
    global _client
    if _client is None:
        region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-south-1"
        _client = boto3.client("dynamodb", region_name=region)
    return _client


def reset_client():
    global _client
    _client = None


# ---------------------------------------------------------------- time, ids, logs
def now():
    return int(time.time())


def now_ms():
    return int(time.time() * 1000)


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def log(decision, **fields):
    print(json.dumps({"decision": decision, **fields}, default=str, sort_keys=True))


# ---------------------------------------------------------------- (de)serialisation
def _prep(value):
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _prep(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [_prep(v) for v in value]
    return value


def _fix(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _fix(v) for k, v in value.items()}
    if isinstance(value, (list, set, tuple)):
        return [_fix(v) for v in value]
    return value


def ser(item):
    return {k: _serializer.serialize(_prep(v)) for k, v in item.items() if v is not None}


def deser(item):
    return {k: _fix(_deserializer.deserialize(v)) for k, v in item.items()}


# ---------------------------------------------------------------- expressions
_NAME = re.compile(r"#(\w+)")
_VALUE = re.compile(r":(\w+)")


def _expression_maps(text, values):
    names = {f"#{n}": n for n in set(_NAME.findall(text))}
    used = {f":{v}": _serializer.serialize(_prep(values[v])) for v in set(_VALUE.findall(text))}
    return names, used


def _with_expressions(op, update, cond, values):
    text = " ".join(part for part in (update, cond) if part)
    names, used = _expression_maps(text, values)
    if update:
        op["UpdateExpression"] = update
    if cond:
        op["ConditionExpression"] = cond
    if names:
        op["ExpressionAttributeNames"] = names
    if used:
        op["ExpressionAttributeValues"] = used
    return op


def t_put(item, cond=None, **values):
    op = {"TableName": table_name(), "Item": ser(item)}
    return {"Put": _with_expressions(op, None, cond, values)}


def t_update(pk, sk, update, cond=None, **values):
    op = {"TableName": table_name(), "Key": {"pk": {"S": pk}, "sk": {"S": sk}}}
    return {"Update": _with_expressions(op, update, cond, values)}


# ---------------------------------------------------------------- reads (consistent)
def get(pk, sk, consistent=True):
    resp = client().get_item(
        TableName=table_name(), Key={"pk": {"S": pk}, "sk": {"S": sk}}, ConsistentRead=consistent
    )
    return deser(resp["Item"]) if "Item" in resp else None


def query(pk, prefix=None):
    cond = "#pk = :pk" + (" AND begins_with(#sk, :pre)" if prefix else "")
    values = {"pk": pk, "pre": prefix}
    names, used = _expression_maps(cond, values)
    out, start = [], None
    while True:
        args = dict(
            TableName=table_name(), KeyConditionExpression=cond, ConsistentRead=True,
            ExpressionAttributeNames=names, ExpressionAttributeValues=used,
        )
        if start:
            args["ExclusiveStartKey"] = start
        resp = client().query(**args)
        out.extend(deser(i) for i in resp.get("Items", []))
        start = resp.get("LastEvaluatedKey")
        if not start:
            return out


def scan(entity, **equals):
    """Strongly consistent filtered Scan. Fine at demo scale; not scalable (documented)."""
    names, values, parts = {"#entity": "entity"}, {":entity": {"S": entity}}, ["#entity = :entity"]
    for i, (field, value) in enumerate(equals.items()):
        names[f"#f{i}"] = field
        values[f":f{i}"] = _serializer.serialize(_prep(value))
        parts.append(f"#f{i} = :f{i}")
    out, start = [], None
    while True:
        args = dict(
            TableName=table_name(), FilterExpression=" AND ".join(parts), ConsistentRead=True,
            ExpressionAttributeNames=names, ExpressionAttributeValues=values,
        )
        if start:
            args["ExclusiveStartKey"] = start
        resp = client().scan(**args)
        out.extend(deser(i) for i in resp.get("Items", []))
        start = resp.get("LastEvaluatedKey")
        if not start:
            return out


def query_discovery(gsi_pk, max_items=500):
    """GSI read: eventually consistent, discovery only (never authoritative). Paged, bounded."""
    out, start = [], None
    while len(out) < max_items:
        args = dict(TableName=table_name(), IndexName="gsi1", KeyConditionExpression="#p = :p",
                    ExpressionAttributeNames={"#p": "gsi1pk"}, ExpressionAttributeValues={":p": {"S": gsi_pk}})
        if start:
            args["ExclusiveStartKey"] = start
        resp = client().query(**args)
        out.extend(deser(i) for i in resp.get("Items", []))
        start = resp.get("LastEvaluatedKey")
        if not start:
            break
    return out[:max_items]


# ---------------------------------------------------------------- transactions
def transact(items):
    try:
        client().transact_write_items(TransactItems=items)
    except ClientError as err:
        code = err.response.get("Error", {}).get("Code")
        if code in RETRYABLE_CODES:
            raise TxCancelled(err.response.get("CancellationReasons")) from err
        raise


def request_hash(ctx):
    blob = json.dumps(
        {"action": ctx.action, "actor": ctx.actor_id, "payload": ctx.payload}, sort_keys=True, default=str
    )
    return hashlib.sha256(blob.encode()).hexdigest()


def _replay(record, rhash):
    if record["requestHash"] != rhash:
        raise ApiError(422, "IDEMPOTENCY_KEY_REUSED", "This request key was already used for a different request.")
    body = json.loads(record["response"])
    body["replay"] = True
    return 200, body


def run_write(ctx, plan):
    """Run `plan() -> (items, response, status)` as one idempotent transaction."""
    rhash = request_hash(ctx)
    idem_pk = f"IDEM#{ctx.actor_id}#{ctx.key}"
    for attempt in range(MAX_ATTEMPTS):
        record = get(idem_pk, "META")
        if record:
            return _replay(record, rhash)
        try:
            items, response, status = plan()
        except ApiError:
            # A concurrent duplicate may have committed between our check and our read of the
            # state. Its stored result wins: report a replay, never a conflict with ourselves.
            record = get(idem_pk, "META")
            if record:
                return _replay(record, rhash)
            raise
        idem = {
            "pk": idem_pk, "sk": "META", "entity": "IDEM", "requestHash": rhash,
            "response": json.dumps(response, default=str), "status": status,
            "ttl": now() + IDEM_TTL_SECONDS,
        }
        try:
            transact(items + [t_put(idem, "attribute_not_exists(#pk)")])
            return status, response
        except TxCancelled:
            time.sleep(random.uniform(0.01, 0.05) * (attempt + 1))
    raise ApiError(503, "RETRYABLE", "Busy right now. Please retry with the same request.")


class Ctx:
    def __init__(self, action, actor, key, payload, trace):
        self.action = action
        self.actor = actor
        self.key = key
        self.payload = payload
        self.trace = trace

    @property
    def actor_id(self):
        return self.actor["id"]

    @property
    def role(self):
        return self.actor["role"]

    def uid(self, tag):
        """Deterministic per (actor, key, tag), so retries resend identical items."""
        return uuid.uuid5(NAMESPACE, f"{self.actor_id}:{self.key}:{tag}").hex[:16]

    def event(self, pk, kind, tag="evt", **detail):
        ms = now_ms()
        item = {
            "pk": pk, "sk": f"EVT#{ms:013d}#{self.uid(tag)}", "entity": "EVT", "type": kind,
            "actor": self.actor_id, "role": self.role, "at": iso(ms // 1000), "traceId": self.trace,
        }
        item.update(detail)
        return t_put(item)
