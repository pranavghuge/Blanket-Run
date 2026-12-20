"""Quantified, versioned shelter requests (R2, R10) and the over-commit evaluation."""
from . import validate as v
from botocore.exceptions import ClientError

from .common import ApiError, TxCancelled, get, iso, log, now, query, run_write, scan, t_put, t_update, transact
from .exceptions import exception_item
from .perms import own_shelter

URGENCY_RANK = {"URGENT": 0, "HIGH": 1, "NORMAL": 2}
PROTECTED = ("RESERVED", "PICKED_UP", "BLOCKED")


def _gsi_sort(urgency, needed_by, request_id):
    return f"{URGENCY_RANK[urgency]}#{needed_by}#{request_id}"


def _version_item(req, ctx, reason=None):
    return {
        "pk": req["pk"], "sk": f"REQV#{req['id']}#{req['version']:05d}", "entity": "REQV", "requestId": req["id"],
        "version": req["version"], "qtyRequested": req["qtyRequested"], "outstanding": req["outstanding"],
        "urgency": req["urgency"], "neededBy": req["neededBy"], "actor": ctx.actor_id, "role": ctx.role,
        "at": iso(now()), "reason": reason,
    }


def _head(shelter_id, request_id):
    req = get(f"SHELTER#{shelter_id}", f"REQ#{request_id}")
    if not req:
        raise ApiError(404, "NOT_FOUND", "That request does not exist.")
    return req


def _view(req):
    keys = ("id", "shelterId", "category", "sizeBand", "minGrade", "qtyRequested", "outstanding", "qtyCommitted",
            "qtyDelivered", "urgency", "neededBy", "receivingWindow", "status", "version")
    return {k: req.get(k) for k in keys}


def create_request(ctx):
    p = ctx.payload
    shelter_id = v.ident(p, "shelterId")
    own_shelter(ctx, shelter_id)
    request_id = v.ident(p, "requestId")
    category = v.choice(p, "category", v.CATEGORIES)
    qty = v.integer(p, "quantity", 1, 100000)
    urgency = v.choice(p, "urgency", v.URGENCIES)
    needed_by = v.date(p, "neededBy")
    req = {
        "pk": f"SHELTER#{shelter_id}", "sk": f"REQ#{request_id}", "entity": "REQ", "id": request_id,
        "shelterId": shelter_id, "category": category, "sizeBand": v.size_for(category, p),
        "minGrade": v.choice(p, "minGrade", v.GRADES, required=False, default="B"),
        "qtyRequested": qty, "outstanding": qty, "qtyCommitted": 0, "qtyDelivered": 0,
        "urgency": urgency, "neededBy": needed_by, "receivingWindow": v.text(p, "receivingWindow", 60),
        "status": "OPEN", "version": 1, "createdAt": iso(now()), "createdBy": ctx.actor_id,
        "gsi1pk": "REQ_OPEN", "gsi1sk": _gsi_sort(urgency, needed_by, request_id),
    }

    def plan():
        if not get(f"SHELTER#{shelter_id}", "META"):
            raise ApiError(404, "NOT_FOUND", "That shelter does not exist.")
        if get(req["pk"], req["sk"]):
            raise ApiError(409, "ALREADY_EXISTS", f"Request {request_id} already exists.")
        items = [
            t_put(req, "attribute_not_exists(#pk)"),
            t_put(_version_item(req, ctx, "created")),
            ctx.event(req["pk"], "CREATE_REQUEST", requestId=request_id, qty=qty),
        ]
        return items, {"requestId": request_id, "version": 1, "request": _view(req)}, 201

    return run_write(ctx, plan)


def edit_request(ctx):
    p = ctx.payload
    shelter_id = v.ident(p, "shelterId")
    own_shelter(ctx, shelter_id)
    request_id = v.ident(p, "requestId")
    base_version = v.integer(p, "version", 1, 100000)
    new_qty = v.integer(p, "quantity", 0, 100000)
    reason = v.text(p, "reason", 200)

    def plan():
        req = _head(shelter_id, request_id)
        if req["version"] != base_version:
            raise ApiError(409, "STALE_VERSION", "Someone else edited this request. Reload to see version "
                           f"{req['version']}.", _view(req))
        if req["status"] != "OPEN":
            raise ApiError(409, "REQUEST_CLOSED", "This request is no longer open.", _view(req))
        urgency = v.choice(p, "urgency", v.URGENCIES, required=False, default=req["urgency"])
        needed_by = v.date(p, "neededBy") if p.get("neededBy") else req["neededBy"]
        delta = new_qty - req["qtyRequested"]
        after = {**req, "qtyRequested": new_qty, "outstanding": req["outstanding"] + delta,
                 "version": req["version"] + 1, "urgency": urgency, "neededBy": needed_by}
        update = (
            "SET #qtyRequested = :n, #outstanding = #outstanding + :d, #version = #version + :one, "
            "#urgency = :urg, #neededBy = :nb, #gsi1sk = :gs"
        )
        items = [
            t_update(req["pk"], req["sk"], update, "#version = :v AND #status = :open",
                     n=new_qty, d=delta, one=1, urg=urgency, nb=needed_by,
                     gs=_gsi_sort(urgency, needed_by, request_id), v=base_version, open="OPEN"),
            t_put(_version_item(after, ctx, reason)),
            ctx.event(req["pk"], "EDIT_REQUEST", requestId=request_id, fromQty=req["qtyRequested"], toQty=new_qty),
        ]
        return items, {"requestId": request_id, "version": after["version"], "request": _view(after)}, 200

    status, body = run_write(ctx, plan)
    body["evaluation"] = safe_evaluate(shelter_id, request_id, ctx.actor_id)
    return status, body


def evaluate_request(ctx):
    shelter_id = v.ident(ctx.payload, "shelterId")
    request_id = v.ident(ctx.payload, "requestId")
    _head(shelter_id, request_id)
    return 200, {"evaluation": evaluate(shelter_id, request_id, ctx.actor_id)}


def _overcommit_exception(req, bundles):
    safe = [b for b in bundles if b["status"] == "AVAILABLE"]
    held = [b for b in bundles if b["status"] in PROTECTED]
    over = -req["outstanding"]
    options = [
        {"action": "dissolve", "bundleId": b["id"], "label": f"Dissolve unclaimed bundle {b['id']}: +{b['qty']} to stock"}
        for b in safe
    ] + [
        {"action": "note", "bundleId": b["id"],
         "label": f"Bundle {b['id']} is {b['status'].lower().replace('_', ' ')}: keep, reroute or accept overfill"}
        for b in held
    ]
    item = exception_item(
        "OVER_COMMITTED", req["id"], "HIGH",
        f"Request {req['id']} is over-committed by {over} after version {req['version']}.", options,
        requestId=req["id"], shelterId=req["shelterId"], over=over, forVersion=req["version"],
        safeBundles=[b["id"] for b in safe],
        protectedBundles=[{"id": b["id"], "status": b["status"], "qty": b["qty"]} for b in held],
    )
    return item


def safe_evaluate(shelter_id, request_id, actor_id):
    """Follow-up work after a committed change. It is idempotent and re-runs on a replay, so a failure here
    must never turn a committed write into an error: report it and let the next evaluation catch up."""
    try:
        return evaluate(shelter_id, request_id, actor_id)
    except (TxCancelled, ClientError, ApiError) as err:
        log("EVALUATION_FAILED", requestId=request_id, error=repr(err))
        return {"error": "EVALUATION_PENDING"}


def evaluate(shelter_id, request_id, actor_id):
    """Post-commit evaluation. Idempotent. Never touches a bundle (I8, B04)."""
    req = _head(shelter_id, request_id)
    exc_pk = f"EXC#OVER_COMMITTED-{request_id}"
    exc = get(exc_pk, "META")
    result = {"overCommitted": req["outstanding"] < 0, "status": req["status"]}
    if req["outstanding"] < 0:
        stays_resolved = exc and exc["status"] == "RESOLVED" and exc.get("forVersion") == req["version"]
        if not stays_resolved:
            bundles = scan("BUNDLE", requestId=request_id)
            guard = ("attribute_not_exists(#pk) OR #status = :open "
                     "OR (#status = :resolved AND #forVersion <> :ver)")
            transact([t_put(_overcommit_exception(req, bundles), guard, open="OPEN", resolved="RESOLVED",
                            ver=req["version"])])
            result["exception"] = exc_pk[4:]
    elif exc and exc["status"] == "OPEN":
        transact([t_update(exc_pk, "META",
                           "SET #status = :r, #note = :n, #resolvedBy = :by, #resolvedAt = :at REMOVE #gsi1pk, #gsi1sk",
                           "#status = :o", r="RESOLVED", n="Demand is back within commitments.", by=actor_id,
                           at=iso(now()), o="OPEN")])
    result["status"] = _settle_status(req)
    return result


def _settle_status(req):
    """Fulfil or reopen a request from its counters. Conditional on the status read."""
    # committed includes delivered units, so "nothing in flight" means committed == delivered
    fulfilled = req["qtyCommitted"] == req["qtyDelivered"] and req["outstanding"] <= 0 and req["qtyDelivered"] > 0
    if req["status"] == "OPEN" and fulfilled:
        transact([t_update(req["pk"], req["sk"], "SET #status = :f REMOVE #gsi1pk, #gsi1sk",
                           "#status = :o AND #outstanding <= :zero AND #qtyCommitted = #qtyDelivered",
                           f="FULFILLED", o="OPEN", zero=0)])
        return "FULFILLED"
    if req["status"] == "FULFILLED" and req["outstanding"] > 0:
        transact([t_update(req["pk"], req["sk"], "SET #status = :o, #gsi1pk = :gp, #gsi1sk = :gs",
                           "#status = :f AND #outstanding > :zero", zero=0,
                           o="OPEN", gp="REQ_OPEN", f="FULFILLED",
                           gs=_gsi_sort(req["urgency"], req["neededBy"], req["id"]))])
        return "OPEN"
    return req["status"]


def settle(shelter_id, request_id):
    """Public hook for other modules (delivery, pickup, dissolve)."""
    return _settle_status(_head(shelter_id, request_id))


def shelter_view(ctx):
    shelter_id = v.ident(ctx.payload, "shelterId")
    own_shelter(ctx, shelter_id)
    shelter = get(f"SHELTER#{shelter_id}", "META")
    if not shelter:
        raise ApiError(404, "NOT_FOUND", "That shelter does not exist.")
    requests = [_view(r) for r in query(f"SHELTER#{shelter_id}", "REQ#")]
    from .bundles import public_view

    incoming = [public_view(b, ctx.actor) for b in scan("BUNDLE", shelterId=shelter_id) if b["status"] != "CANCELLED"]
    return 200, {"shelter": {"id": shelter_id, "name": shelter["name"], "locality": shelter["locality"]},
                 "requests": requests, "incoming": incoming}


def request_history(ctx):
    shelter_id = v.ident(ctx.payload, "shelterId")
    request_id = v.ident(ctx.payload, "requestId")
    own_shelter(ctx, shelter_id)
    versions = query(f"SHELTER#{shelter_id}", f"REQV#{request_id}#")
    rows = [{k: r.get(k) for k in ("version", "qtyRequested", "outstanding", "urgency", "neededBy", "actor", "at",
                                   "reason")} for r in versions]
    return 200, {"requestId": request_id, "versions": rows}
