"""Bundles: allocate, dissolve, claim, release, pickup, delivery (R3-R9, R11).

A bundle is a fixed, indivisible quantity for one request. Quantity counters live only on
lots and requests. Claim and release move a bundle between states and touch no counter, so
"stock returns exactly once" holds by construction. After pickup nothing returns to stock.
"""
from . import validate as v
from .common import ApiError, Ctx, get, iso, now, query, query_discovery, run_write, scan, t_put, t_update
from .exceptions import put_exception
from .matching import BUNDLE_CAP, GRADE_RANK
from .requests_ import safe_evaluate

AT_POINT = ("AVAILABLE", "RESERVED")
HELD = ("RESERVED", "PICKED_UP", "BLOCKED")
SHOWN = ("id", "status", "version", "qty", "category", "sizeBand", "grade", "neededBy", "fromName", "fromLocality",
         "toName", "toLocality", "reservedUntil", "qtyPickedUp", "qtyMissing", "qtyDelivered", "qtyRejected",
         "qtyUnaccounted", "requestId", "shelterId", "pointId", "lotId")


def public_view(bundle, actor):
    """What an actor may see. Exact addresses only for the volunteer holding it, and coordinators."""
    out = {k: bundle[k] for k in SHOWN if bundle.get(k) is not None}
    holder = bundle.get("reservedBy") == actor["id"]
    out["heldByYou"] = holder
    if actor["role"] == "COORDINATOR":
        out["reservedBy"] = bundle.get("reservedBy")
    if actor["role"] == "COORDINATOR" or (holder and bundle["status"] in HELD):
        out["fromAddress"] = bundle.get("fromAddress")
        out["toAddress"] = bundle.get("toAddress")
    return out


def _bundle(bundle_id):
    bundle = get(f"BUNDLE#{bundle_id}", "META")
    if not bundle:
        raise ApiError(404, "NOT_FOUND", "That bundle does not exist.")
    return bundle


def _conflict(code, message, bundle, ctx):
    return ApiError(409, code, message, public_view(bundle, ctx.actor))


def _avail_attrs(bundle):
    return {"gsi1pk": "AVAIL", "gsi1sk": f"{bundle['neededBy']}#{bundle['id']}"}


# ------------------------------------------------------------------ allocate / dissolve
def allocate(ctx: Ctx):
    p = ctx.payload
    point_id, lot_id = v.ident(p, "pointId"), v.ident(p, "lotId")
    shelter_id, request_id = v.ident(p, "shelterId"), v.ident(p, "requestId")
    qty = v.integer(p, "quantity", 1, BUNDLE_CAP)
    lease = v.integer(p, "leaseSeconds", 5, 14400, required=False, default=5400)

    def plan():
        lot = get(f"POINT#{point_id}", f"LOT#{lot_id}")
        req = get(f"SHELTER#{shelter_id}", f"REQ#{request_id}")
        point, shelter = get(f"POINT#{point_id}", "META"), get(f"SHELTER#{shelter_id}", "META")
        if not (lot and req and point and shelter):
            raise ApiError(404, "NOT_FOUND", "Lot, request, point or shelter not found.")
        fits = (lot["category"] == req["category"] and lot["sizeBand"] == req["sizeBand"]
                and GRADE_RANK[lot["grade"]] <= GRADE_RANK[req["minGrade"]])
        if not fits:
            raise ApiError(409, "CONSTRAINT_MISMATCH", "This lot does not match the request's item, size or grade.")
        if req["status"] != "OPEN":
            raise ApiError(409, "REQUEST_CLOSED", "This request is no longer open.", {"status": req["status"]})
        if qty > lot["unbundled"]:
            raise ApiError(409, "INSUFFICIENT_STOCK", f"Only {lot['unbundled']} left.", {"unbundled": lot["unbundled"]})
        if qty > req["outstanding"]:
            raise ApiError(409, "EXCEEDS_REQUEST", f"Only {max(req['outstanding'], 0)} still needed.",
                           {"outstanding": req["outstanding"]})
        bundle_id = "B" + ctx.uid("bundle")
        bundle = {
            "pk": f"BUNDLE#{bundle_id}", "sk": "META", "entity": "BUNDLE", "id": bundle_id, "qty": qty,
            "status": "AVAILABLE", "version": 1, "lotId": lot_id, "pointId": point_id, "requestId": request_id,
            "shelterId": shelter_id, "category": lot["category"], "sizeBand": lot["sizeBand"], "grade": lot["grade"],
            "neededBy": req["neededBy"], "leaseSeconds": lease, "fromName": point["name"],
            "fromLocality": point["locality"], "fromAddress": point["address"], "toName": shelter["name"],
            "toLocality": shelter["locality"], "toAddress": shelter["address"], "createdAt": iso(now()),
        }
        bundle.update(_avail_attrs(bundle))
        items = [
            t_update(lot["pk"], lot["sk"], "SET #unbundled = #unbundled - :q, #version = #version + :one",
                     "#unbundled >= :q", q=qty, one=1),
            t_update(req["pk"], req["sk"],
                     "SET #outstanding = #outstanding - :q, #qtyCommitted = #qtyCommitted + :q",
                     "#outstanding >= :q AND #status = :open", q=qty, open="OPEN"),
            t_put(bundle, "attribute_not_exists(#pk)"),
            ctx.event(bundle["pk"], "ALLOCATE", qty=qty, lotId=lot_id, requestId=request_id),
        ]
        return items, {"bundleId": bundle_id, "bundle": public_view(bundle, ctx.actor)}, 201

    return run_write(ctx, plan)


def dissolve(ctx: Ctx):
    bundle_id = v.ident(ctx.payload, "bundleId")
    reason = v.text(ctx.payload, "reason", 200)

    def plan():
        b = _bundle(bundle_id)
        if b["status"] != "AVAILABLE":
            raise _conflict("NOT_AVAILABLE", "Only unclaimed bundles can be dissolved.", b, ctx)
        items = [
            t_update(b["pk"], "META", "SET #status = :c, #version = #version + :one REMOVE #gsi1pk, #gsi1sk",
                     "#status = :a", c="CANCELLED", one=1, a="AVAILABLE"),
            t_update(f"POINT#{b['pointId']}", f"LOT#{b['lotId']}",
                     "SET #unbundled = #unbundled + :q, #version = #version + :one", None, q=b["qty"], one=1),
            t_update(f"SHELTER#{b['shelterId']}", f"REQ#{b['requestId']}",
                     "SET #outstanding = #outstanding + :q, #qtyCommitted = #qtyCommitted - :q",
                     "#qtyCommitted >= :q", q=b["qty"]),
            ctx.event(b["pk"], "DISSOLVE", qty=b["qty"], reason=reason),
        ]
        return items, {"bundleId": bundle_id, "status": "CANCELLED", "returnedToStock": b["qty"]}, 200

    status, body = run_write(ctx, plan)
    b = _bundle(bundle_id)
    body["evaluation"] = safe_evaluate(b["shelterId"], b["requestId"], ctx.actor_id)
    return status, body


# ------------------------------------------------------------------ claim / release
def claim(ctx: Ctx):
    bundle_id = v.ident(ctx.payload, "bundleId")

    def plan():
        b = _bundle(bundle_id)
        ts = now()
        old = None
        if b["status"] == "RESERVED":
            if b["reservedBy"] == ctx.actor_id:
                raise _conflict("ALREADY_HELD", "You already hold this bundle.", b, ctx)
            if b["reservedUntil"] >= ts:
                raise _conflict("BUNDLE_TAKEN", "Someone claimed this just now. Nothing changed for you.", b, ctx)
            old = b
        elif b["status"] != "AVAILABLE":
            raise _conflict("NOT_AVAILABLE", "This bundle is no longer available.", b, ctx)
        res_id, until = ctx.uid("res"), ts + b["leaseSeconds"]
        update = ("SET #status = :res, #reservedBy = :me, #reservationId = :rid, #reservedUntil = :until, "
                  "#version = #version + :one REMOVE #gsi1pk, #gsi1sk")
        if old:
            cond, extra = "#status = :res AND #reservationId = :old AND #reservedUntil < :now", {
                "old": old["reservationId"], "now": ts}
        else:
            cond, extra = "#status = :avail", {"avail": "AVAILABLE"}
        items = [t_update(b["pk"], "META", update, cond, res="RESERVED", me=ctx.actor_id, rid=res_id, until=until,
                          one=1, **extra)]
        if old:
            items.append(t_update(b["pk"], f"RES#{old['reservationId']}", "SET #status = :rel, #releasedAt = :at",
                                  "#status = :act", rel="RELEASED", at=iso(ts), act="ACTIVE"))
        items.append(t_put({
            "pk": b["pk"], "sk": f"RES#{res_id}", "entity": "RES", "id": res_id, "bundleId": bundle_id,
            "volunteerId": ctx.actor_id, "status": "ACTIVE", "expiresAt": until, "createdAt": iso(ts),
        }))
        items.append(ctx.event(b["pk"], "TAKEOVER" if old else "CLAIM", reservationId=res_id,
                               tookFrom=old["reservedBy"] if old else None))
        after = {**b, "status": "RESERVED", "reservedBy": ctx.actor_id, "reservationId": res_id,
                 "reservedUntil": until, "version": b["version"] + 1}
        return items, {"bundle": public_view(after, ctx.actor), "reservedUntil": until}, 200

    return run_write(ctx, plan)


def release(ctx: Ctx):
    bundle_id = v.ident(ctx.payload, "bundleId")
    reason = v.text(ctx.payload, "reason", 200, required=ctx.role == "COORDINATOR")

    def plan():
        b = _bundle(bundle_id)
        if b["status"] == "AVAILABLE":
            raise _conflict("ALREADY_RELEASED", "Already released.", b, ctx)
        if b["status"] in ("PICKED_UP", "BLOCKED"):
            raise _conflict("GOODS_WITH_YOU", "Goods are with you. Contact your coordinator.", b, ctx)
        if b["status"] != "RESERVED":
            raise _conflict("NOT_RESERVED", "This bundle is not reserved.", b, ctx)
        if ctx.role == "VOLUNTEER" and b["reservedBy"] != ctx.actor_id:
            raise ApiError(403, "FORBIDDEN", "Only the volunteer holding this bundle can release it.")
        update = ("SET #status = :avail, #gsi1pk = :gp, #gsi1sk = :gs, #version = #version + :one "
                  "REMOVE #reservedBy, #reservationId, #reservedUntil")
        gsi = _avail_attrs(b)
        items = [
            t_update(b["pk"], "META", update, "#status = :res AND #reservationId = :rid", avail="AVAILABLE",
                     gp=gsi["gsi1pk"], gs=gsi["gsi1sk"], one=1, res="RESERVED", rid=b["reservationId"]),
            t_update(b["pk"], f"RES#{b['reservationId']}", "SET #status = :rel, #releasedAt = :at",
                     "#status = :act", rel="RELEASED", at=iso(now()), act="ACTIVE"),
            ctx.event(b["pk"], "RELEASE", reservationId=b["reservationId"], reason=reason, releasedHolder=b["reservedBy"]),
        ]
        after = {k: val for k, val in b.items() if k not in ("reservedBy", "reservationId", "reservedUntil")}
        after.update(status="AVAILABLE", version=b["version"] + 1)
        return items, {"bundle": public_view(after, ctx.actor)}, 200

    return run_write(ctx, plan)


# ------------------------------------------------------------------ pickup / delivery
def _holder_only(ctx, bundle, forbidden=False):
    """A volunteer must hold the bundle. After a lease takeover the old holder gets 409 TAKEN_OVER."""
    if ctx.role == "VOLUNTEER" and bundle.get("reservedBy") != ctx.actor_id:
        if forbidden:
            raise ApiError(403, "FORBIDDEN", "Only the volunteer holding this bundle can do this.")
        raise _conflict("TAKEN_OVER", "This bundle is now held by someone else.", bundle, ctx)


def confirm_pickup(ctx: Ctx):
    bundle_id = v.ident(ctx.payload, "bundleId")

    def plan():
        b = _bundle(bundle_id)
        actual = v.integer(ctx.payload, "actualQty", 0, b["qty"])
        if b["status"] != "RESERVED":
            raise _conflict("NOT_RESERVED", "This bundle is not reserved, so pickup cannot be confirmed.", b, ctx)
        _holder_only(ctx, b)
        short = b["qty"] - actual
        update = ("SET #status = :pu, #qtyPickedUp = :a, #qtyMissing = :m, #version = #version + :one")
        items = [
            t_update(b["pk"], "META", update, "#status = :res AND #reservationId = :rid", pu="PICKED_UP", a=actual,
                     m=short, one=1, res="RESERVED", rid=b["reservationId"]),
            t_update(b["pk"], f"RES#{b['reservationId']}", "SET #status = :c", "#status = :act", c="CONSUMED",
                     act="ACTIVE"),
            ctx.event(b["pk"], "PICKUP", expected=b["qty"], actual=actual, missing=short),
        ]
        if short:
            items += [
                t_update(f"POINT#{b['pointId']}", f"LOT#{b['lotId']}",
                         "SET #missing = #missing + :s, #version = #version + :one", None, s=short, one=1),
                t_update(f"SHELTER#{b['shelterId']}", f"REQ#{b['requestId']}",
                         "SET #outstanding = #outstanding + :s, #qtyCommitted = #qtyCommitted - :s",
                         "#qtyCommitted >= :s", s=short),
                put_exception(
                    kind="PICKUP_SHORT", ref=b["id"], severity="MEDIUM",
                    summary=f"Bundle {b['id']}: {short} of {b['qty']} units missing at pickup.",
                    options=[{"action": "note", "label": "Recorded as missing at the point. Re-propose to cover the gap."}],
                    bundleId=b["id"], requestId=b["requestId"], shelterId=b["shelterId"], pointId=b["pointId"],
                    missing=short),
            ]
        after = {**b, "status": "PICKED_UP", "qtyPickedUp": actual, "qtyMissing": short, "version": b["version"] + 1}
        return items, {"bundle": public_view(after, ctx.actor), "missing": short}, 200

    status, body = run_write(ctx, plan)
    if body.get("missing"):
        b = _bundle(bundle_id)
        body["evaluation"] = safe_evaluate(b["shelterId"], b["requestId"], ctx.actor_id)
    return status, body


def cannot_continue(ctx: Ctx):
    bundle_id = v.ident(ctx.payload, "bundleId")
    reason = v.text(ctx.payload, "reason", 200, required=True)

    def plan():
        b = _bundle(bundle_id)
        if b["status"] != "PICKED_UP":
            raise _conflict("NOT_IN_TRANSIT", "Only goods that are picked up can be flagged.", b, ctx)
        _holder_only(ctx, b, forbidden=True)
        items = [
            t_update(b["pk"], "META", "SET #status = :bl, #blockedReason = :r, #version = #version + :one",
                     "#status = :pu", bl="BLOCKED", r=reason, one=1, pu="PICKED_UP"),
            put_exception(
                kind="BLOCKED", ref=b["id"], severity="HIGH",
                summary=f"Bundle {b['id']} ({b['qtyPickedUp']} units) cannot be delivered: {reason}",
                options=[{"action": "note", "label": "Reroute to another shelter"},
                         {"action": "note", "label": "Return to the collection point"},
                         {"action": "note", "label": "Accept and keep trying"}],
                bundleId=b["id"], requestId=b["requestId"], shelterId=b["shelterId"], pointId=b["pointId"]),
            ctx.event(b["pk"], "BLOCKED", reason=reason),
        ]
        after = {**b, "status": "BLOCKED", "version": b["version"] + 1}
        return items, {"bundle": public_view(after, ctx.actor)}, 200

    return run_write(ctx, plan)


def confirm_delivery(ctx: Ctx):
    bundle_id = v.ident(ctx.payload, "bundleId")

    def plan():
        b = _bundle(bundle_id)
        picked = b.get("qtyPickedUp", 0)
        delivered = v.integer(ctx.payload, "delivered", 0, picked)
        rejected = v.integer(ctx.payload, "rejected", 0, picked, required=False, default=0)
        if b["status"] != "PICKED_UP":
            raise _conflict("NOT_IN_TRANSIT", "Only goods in transit can be confirmed as delivered.", b, ctx)
        if ctx.role == "SHELTER" and ctx.actor_id != b["shelterId"]:
            raise ApiError(403, "FORBIDDEN", "A shelter can only confirm its own deliveries.")
        _holder_only(ctx, b, forbidden=True)
        if delivered + rejected > picked:
            raise v.bad("delivered plus rejected cannot exceed what was picked up")
        unaccounted = picked - delivered - rejected
        lost = rejected + unaccounted
        status = "DELIVERED_PARTIAL" if unaccounted else "DELIVERED"
        update = ("SET #status = :st, #qtyDelivered = :d, #qtyRejected = :r, #qtyUnaccounted = :u, "
                  "#version = #version + :one")
        items = [
            t_update(b["pk"], "META", update, "#status = :pu AND #version = :v", st=status, d=delivered, r=rejected,
                     u=unaccounted, one=1, pu="PICKED_UP", v=b["version"]),
            t_update(f"SHELTER#{b['shelterId']}", f"REQ#{b['requestId']}",
                     "SET #qtyDelivered = #qtyDelivered + :d, #qtyCommitted = #qtyCommitted - :lost, "
                     "#outstanding = #outstanding + :lost", "#qtyCommitted >= :lost", d=delivered, lost=lost),
            ctx.event(b["pk"], "DELIVER", delivered=delivered, rejected=rejected, unaccounted=unaccounted),
        ]
        if lost:
            items.append(put_exception(
                kind="PARTIAL_DELIVERY" if unaccounted else "REJECTED_ITEMS", ref=b["id"],
                severity="MEDIUM",
                summary=(f"Bundle {b['id']}: delivered {delivered} of {picked}; {rejected} rejected, "
                         f"{unaccounted} unaccounted."),
                options=[{"action": "note", "label": "Investigate the unaccounted units, then resolve"}],
                bundleId=b["id"], requestId=b["requestId"], shelterId=b["shelterId"], pointId=b["pointId"]))
        after = {**b, "status": status, "qtyDelivered": delivered, "qtyRejected": rejected,
                 "qtyUnaccounted": unaccounted, "version": b["version"] + 1}
        return items, {"bundle": public_view(after, ctx.actor), "unaccounted": unaccounted}, 200

    status, body = run_write(ctx, plan)
    b = _bundle(bundle_id)
    body["evaluation"] = safe_evaluate(b["shelterId"], b["requestId"], ctx.actor_id)
    return status, body


# ------------------------------------------------------------------ reads
def open_bundles(ctx: Ctx):
    """Discovery list from the sparse index. Eventually consistent: a claim re-checks the base item."""
    category = v.choice(ctx.payload, "category", v.CATEGORIES, required=False)
    rows = [b for b in query_discovery("AVAIL") if b.get("status") == "AVAILABLE"]
    if category:
        rows = [b for b in rows if b["category"] == category]
    rows.sort(key=lambda b: (b["neededBy"], b["id"]))
    return 200, {"bundles": [public_view(b, ctx.actor) for b in rows], "asOf": iso(now()), "count": len(rows)}


def my_run(ctx: Ctx):
    rows = scan("BUNDLE", reservedBy=ctx.actor_id)
    rows.sort(key=lambda b: (b["neededBy"], b["id"]))
    return 200, {"bundles": [public_view(b, ctx.actor) for b in rows], "asOf": iso(now())}


def bundle_view(ctx: Ctx):
    return 200, {"bundle": public_view(_bundle(v.ident(ctx.payload, "bundleId")), ctx.actor)}


def trace(ctx: Ctx):
    p = ctx.payload
    if p.get("bundleId"):
        rows = query(f"BUNDLE#{v.ident(p, 'bundleId')}")
    else:
        rows = query(f"POINT#{v.ident(p, 'pointId')}", "MOV#")
    private = () if ctx.role == "COORDINATOR" else ("actor", "volunteerId", "reservedBy", "releasedHolder", "tookFrom",
                                                     "fromAddress", "toAddress", "createdBy")
    clean = [{k: val for k, val in r.items() if k not in ("pk", "gsi1pk", "gsi1sk") + private} for r in rows]
    return 200, {"items": clean, "count": len(clean)}
