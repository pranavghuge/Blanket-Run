"""Lambda entry point: one JSON-action API behind a Function URL."""
import base64
import json
import re

from . import audit, bundles, exceptions, perms, requests_, stock
from . import validate as v
from .common import ApiError, Ctx, log, table_name

MAX_BODY_BYTES = 16 * 1024

READS = {
    "directory": stock.directory,
    "stock": stock.stock,
    "openBundles": bundles.open_bundles,
    "myRun": bundles.my_run,
    "shelterView": requests_.shelter_view,
    "requestHistory": requests_.request_history,
    "proposals": audit.proposals,
    "exceptions": exceptions.list_exceptions,
    "conservation": audit.conservation,
    "bundle": bundles.bundle_view,
    "trace": bundles.trace,
}
WRITES = {
    "createPoint": stock.create_point,
    "createShelter": stock.create_shelter,
    "receive": stock.receive,
    "quarantine": stock.quarantine,
    "adjust": stock.adjust,
    "createRequest": requests_.create_request,
    "editRequest": requests_.edit_request,
    "evaluateRequest": requests_.evaluate_request,
    "allocate": bundles.allocate,
    "dissolve": bundles.dissolve,
    "claim": bundles.claim,
    "release": bundles.release,
    "confirmPickup": bundles.confirm_pickup,
    "cannotContinue": bundles.cannot_continue,
    "confirmDelivery": bundles.confirm_delivery,
    "resolveException": exceptions.resolve_exception,
}


def _snake(name):
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


def _parse(event):
    raw = event.get("body") or ""
    if not isinstance(raw, str) or len(raw) > MAX_BODY_BYTES * 2:
        raise v.bad("Request body is too large")
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw, validate=True).decode("utf-8", "replace")
        except ValueError as err:
            raise v.bad("Body could not be decoded") from err
    if len(raw.encode("utf-8")) > MAX_BODY_BYTES:
        raise v.bad("Request body is too large")
    try:
        body = json.loads(raw)
    except ValueError as err:
        raise v.bad("Body must be JSON") from err
    if not isinstance(body, dict):
        raise v.bad("Body must be a JSON object")
    return body


def _build_ctx(body):
    action = body.get("action")
    if action == "ping":
        return "ping", None
    if not isinstance(action, str) or action not in perms.ACTION_ROLES:
        raise v.bad("Unknown action")
    actor = body.get("actor")
    if (not isinstance(actor, dict) or not isinstance(actor.get("id"), str) or not v.ID_RE.match(actor["id"])
            or actor.get("role") not in v.ROLES):
        raise v.bad("actor needs a valid id and role")
    payload = body.get("payload") or {}
    if not isinstance(payload, dict):
        raise v.bad("payload must be an object")
    key = body.get("idempotencyKey")
    if action in perms.WRITE_ROLES and (not isinstance(key, str) or not v.KEY_RE.match(key)):
        raise v.bad("idempotencyKey (8-80 letters, digits, - _ . :) is required for changes")
    trace = body.get("traceId")
    trace = trace if isinstance(trace, str) and len(trace) <= 64 else None
    return action, Ctx(action, {"id": actor["id"], "role": actor["role"]}, key, payload, trace)


def _entity(ctx):
    for name in ("bundleId", "requestId", "lotId", "exceptionId", "pointId", "shelterId"):
        if ctx and ctx.payload.get(name):
            return str(ctx.payload[name])
    return None


def execute(body):
    """Run one request. Returns (status, dict). Logs one structured line per decision."""
    ctx = None
    try:
        action, ctx = _build_ctx(body)
        if action == "ping":
            return 200, {"ok": True, "table": table_name()}
        perms.check(action, ctx.actor)
        fn = WRITES.get(action) or READS[action]
        status, out = fn(ctx)
        decision = "REPLAY" if out.get("replay") else f"{_snake(action)}_OK"
        log(decision, action=action, entity=_entity(ctx), actor=ctx.actor_id, key=ctx.key, traceId=ctx.trace)
        return status, out
    except ApiError as err:
        action = body.get("action") if isinstance(body, dict) else None
        decision = {403: "FORBIDDEN", 422: "KEY_REUSED", 503: "RETRY_EXHAUSTED", 400: "BAD_REQUEST"}.get(
            err.status, f"{_snake(str(action))}_CONFLICT" if err.status == 409 else "NOT_FOUND")
        log(decision, action=action, code=err.code, entity=_entity(ctx), actor=ctx.actor_id if ctx else None,
            key=ctx.key if ctx else None, traceId=ctx.trace if ctx else None)
        out = {"error": err.code, "message": err.message}
        if err.current is not None:
            out["current"] = err.current
        return err.status, out


def handler(event, context=None):
    try:
        status, out = execute(_parse(event))
    except ApiError as err:
        log("BAD_REQUEST", code=err.code)
        status, out = err.status, {"error": err.code, "message": err.message}
    except Exception as err:  # unexpected: log detail server-side, keep the response generic
        log("INTERNAL_ERROR", error=repr(err))
        status, out = 500, {"error": "INTERNAL_ERROR", "message": "Something went wrong. Please retry."}
    return {"statusCode": status, "headers": {"content-type": "application/json"}, "body": json.dumps(out, default=str)}
