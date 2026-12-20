"""Lambda entry point: one JSON-action API behind a Function URL."""
import base64
import json
import re

from . import audit, authz, bundles, exceptions, identity, perms, requests_, stock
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


def _build_ctx(body, principal):
    """Build the request context. The caller is the verified principal; any `actor` in the body is ignored."""
    action = body.get("action")
    if not isinstance(action, str) or action not in perms.ACTION_ROLES:
        raise v.bad("Unknown action")
    payload = body.get("payload") or {}
    if not isinstance(payload, dict):
        raise v.bad("payload must be an object")
    key = body.get("idempotencyKey")
    if action in perms.WRITE_ROLES and (not isinstance(key, str) or not v.KEY_RE.match(key)):
        raise v.bad("idempotencyKey (8-80 letters, digits, - _ . :) is required for changes")
    trace = body.get("traceId")
    trace = trace if isinstance(trace, str) and len(trace) <= 64 else None
    return action, Ctx(action, principal, key, payload, trace)


def _entity(ctx):
    for name in ("bundleId", "requestId", "lotId", "exceptionId", "pointId", "shelterId"):
        if ctx and ctx.payload.get(name):
            return str(ctx.payload[name])
    return None


def _login(body, source):
    token, expires, principal = identity.login(body.get("code"), source)
    log("LOGIN_OK", actor=principal["id"], role=principal["role"])
    return 200, {"token": token, "expiresAt": expires,
                 "principal": {"id": principal["id"], "role": principal["role"], "name": principal["name"],
                               "scope": principal["scope"]}}


def execute(body, token=None, source="unknown"):
    """Run one request. Returns (status, dict, authz summary). Logs one structured line per decision."""
    ctx = None
    try:
        action = body.get("action")
        if action == "ping":
            return 200, {"ok": True, "table": table_name()}, None
        if action == "login":
            return (*_login(body, source), None)
        principal = identity.verify(token)  # 401 unless a valid session; the body never names the caller
        action, ctx = _build_ctx(body, principal)
        authz.authorize(ctx)  # Cedar decides before any business logic or database write
        fn = WRITES.get(action) or READS[action]
        status, out = fn(ctx)
        decision = "REPLAY" if out.get("replay") else f"{_snake(action)}_OK"
        log(decision, action=action, entity=_entity(ctx), actor=ctx.actor_id, key=ctx.key, traceId=ctx.trace)
        return status, out, getattr(ctx, "authz", None)
    except ApiError as err:
        action = body.get("action") if isinstance(body, dict) else None
        if err.code == "UNAUTHENTICATED":
            log("LOGIN_FAILED" if action == "login" else "UNAUTHENTICATED", action=action)
        decision = {401: "UNAUTHENTICATED", 403: "FORBIDDEN", 422: "KEY_REUSED", 429: "THROTTLED",
                    503: "RETRY_EXHAUSTED", 400: "BAD_REQUEST"}.get(
            err.status, f"{_snake(str(action))}_CONFLICT" if err.status == 409 else "NOT_FOUND")
        if err.code != "UNAUTHENTICATED":
            log(decision, action=action, code=err.code, entity=_entity(ctx),
                actor=ctx.actor_id if ctx else None, key=ctx.key if ctx else None, traceId=ctx.trace if ctx else None)
        out = {"error": err.code, "message": err.message}
        if err.current is not None:
            out["current"] = err.current
        return err.status, out, getattr(ctx, "authz", None)


def _bearer(event):
    headers = {str(k).lower(): val for k, val in (event.get("headers") or {}).items()}
    value = headers.get("authorization", "")
    return value[7:].strip() if isinstance(value, str) and value[:7].lower() == "bearer " else None


def _source(event):
    http = (event.get("requestContext") or {}).get("http") or {}
    return str(http.get("sourceIp") or "unknown")[:64]  # never trust a client-supplied forwarding header


def handler(event, context=None):
    authz_summary = None
    try:
        status, out, authz_summary = execute(_parse(event), _bearer(event), _source(event))
    except ApiError as err:
        log("BAD_REQUEST", code=err.code)
        status, out = err.status, {"error": err.code, "message": err.message}
    except Exception as err:  # unexpected: log detail server-side, keep the response generic
        log("INTERNAL_ERROR", error=repr(err))
        status, out = 500, {"error": "INTERNAL_ERROR", "message": "Something went wrong. Please retry."}
    headers = {"content-type": "application/json"}
    if authz_summary:
        headers["x-authz"] = f"{authz_summary['engine']} {authz_summary['decision']} {','.join(authz_summary['policies'])}"
    return {"statusCode": status, "headers": headers, "body": json.dumps(out, default=str)}
