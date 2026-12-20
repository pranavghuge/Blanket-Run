"""Collection points, shelters and lot stock (R1, R6, R11)."""
from . import validate as v
from .common import ApiError, get, query, run_write, scan, t_put, t_update, now_ms, iso, now
from .perms import own_shelter  # noqa: F401  (re-exported for symmetry)

LIVE_AT_POINT = ("AVAILABLE", "RESERVED")
IN_TRANSIT = ("PICKED_UP", "BLOCKED")
DELIVERED = ("DELIVERED", "DELIVERED_PARTIAL")


def _place(ctx, entity, prefix):
    p = ctx.payload
    place_id = v.ident(p, "id")
    item = {
        "pk": f"{prefix}#{place_id}", "sk": "META", "entity": entity, "id": place_id,
        "name": v.text(p, "name", 80, required=True), "locality": v.text(p, "locality", 80, required=True),
        "address": v.text(p, "address", 120, required=True),
        "lat": v.number(p, "lat", -90, 90), "lon": v.number(p, "lon", -180, 180),
        "createdBy": ctx.actor_id, "createdAt": iso(now()),
    }
    if entity == "SHELTER":
        item["receivingWindow"] = v.text(p, "receivingWindow", 60)

    def plan():
        items = [
            t_put(item, "attribute_not_exists(#pk)"),
            ctx.event(item["pk"], f"CREATE_{entity}"),
        ]
        if get(item["pk"], "META"):
            raise ApiError(409, "ALREADY_EXISTS", f"{entity.title()} {place_id} already exists.")
        return items, {"id": place_id}, 201

    return run_write(ctx, plan)


def create_point(ctx):
    return _place(ctx, "POINT", "POINT")


def create_shelter(ctx):
    return _place(ctx, "SHELTER", "SHELTER")


def _lot_key(p):
    return f"POINT#{v.ident(p, 'pointId')}", f"LOT#{v.ident(p, 'lotId')}"


def _lot_counters(lot):
    base = lot or {}
    return {k: base.get(k, 0) for k in ("received", "unbundled", "quarantined", "missing")}


def _need_lot(pk, sk):
    lot = get(pk, sk)
    if not lot:
        raise ApiError(404, "NOT_FOUND", "That stock lot does not exist.")
    return lot


def _movement(ctx, pk, kind, lot_id, **detail):
    ms = now_ms()
    item = {
        "pk": pk, "sk": f"MOV#{ms:013d}#{ctx.uid('mov')}", "entity": "MOV", "type": kind, "lotId": lot_id,
        "actor": ctx.actor_id, "role": ctx.role, "at": iso(ms // 1000), "traceId": ctx.trace,
    }
    item.update(detail)
    return t_put(item)


def receive(ctx):
    p = ctx.payload
    pk, sk = _lot_key(p)
    category = v.choice(p, "category", v.CATEGORIES)
    size = v.size_for(category, p)
    grade = v.choice(p, "grade", v.GRADES)
    qty = v.integer(p, "quantity", 1, 100000)

    def plan():
        if not get(pk, "META"):
            raise ApiError(404, "NOT_FOUND", "That collection point does not exist.")
        lot = get(pk, sk)
        if lot and (lot["category"] != category or lot["sizeBand"] != size or lot["grade"] != grade):
            raise ApiError(409, "LOT_MISMATCH", "This lot holds a different item type or grade.")
        update = (
            "SET #entity = :ent, #id = :id, #pointId = :pid, #category = :cat, #sizeBand = :size, "
            "#grade = :grade, #quarantined = if_not_exists(#quarantined, :zero), "
            "#missing = if_not_exists(#missing, :zero) "
            "ADD #received :q, #unbundled :q, #version :one"
        )
        items = [
            t_update(
                pk, sk, update,
                "attribute_not_exists(#pk) OR (#category = :cat AND #sizeBand = :size AND #grade = :grade)",
                ent="LOT", id=p["lotId"], pid=p["pointId"], cat=category, size=size,
                grade=grade, zero=0, q=qty, one=1,
            ),
            _movement(ctx, pk, "RECEIVE", p["lotId"], qty=qty),
        ]
        after = _lot_counters(lot)
        after["received"] += qty
        after["unbundled"] += qty
        return items, {"lotId": p["lotId"], "lot": after}, 201

    return run_write(ctx, plan)


def quarantine(ctx):
    p = ctx.payload
    pk, sk = _lot_key(p)
    qty = v.integer(p, "quantity", 1, 100000)
    reason = v.choice(p, "reason", v.QUARANTINE_REASONS)

    def plan():
        lot = _need_lot(pk, sk)
        if qty > lot["unbundled"]:
            raise ApiError(409, "INSUFFICIENT_STOCK", f"Only {lot['unbundled']} left to quarantine.",
                           {"unbundled": lot["unbundled"]})
        update = "SET #unbundled = #unbundled - :q, #quarantined = #quarantined + :q, #version = #version + :one"
        items = [
            t_update(pk, sk, update, "#unbundled >= :q", q=qty, one=1),
            _movement(ctx, pk, "QUARANTINE", p["lotId"], qty=qty, reason=reason),
        ]
        after = _lot_counters(lot)
        after["unbundled"] -= qty
        after["quarantined"] += qty
        return items, {"lotId": p["lotId"], "lot": after}, 200

    return run_write(ctx, plan)


def adjust(ctx):
    """Compensating stock correction: a reason is mandatory (I10, failure mode 9/15)."""
    p = ctx.payload
    pk, sk = _lot_key(p)
    delta = v.integer(p, "delta", -100000, 100000)
    if delta == 0:
        raise v.bad("delta must not be 0")
    reason = v.text(p, "reason", 200, required=True)
    qty = abs(delta)

    def plan():
        lot = _need_lot(pk, sk)
        if delta < 0:
            if qty > lot["unbundled"]:
                raise ApiError(409, "INSUFFICIENT_STOCK", f"Only {lot['unbundled']} unbundled to write down.",
                               {"unbundled": lot["unbundled"]})
            update = "SET #unbundled = #unbundled - :q, #missing = #missing + :q, #version = #version + :one"
            cond = "#unbundled >= :q"
        else:
            if qty > lot["missing"]:
                raise ApiError(409, "NOTHING_MISSING", f"Only {lot['missing']} recorded as missing.",
                               {"missing": lot["missing"]})
            update = "SET #unbundled = #unbundled + :q, #missing = #missing - :q, #version = #version + :one"
            cond = "#missing >= :q"
        items = [
            t_update(pk, sk, update, cond, q=qty, one=1),
            _movement(ctx, pk, "ADJUST", p["lotId"], delta=delta, reason=reason),
        ]
        after = _lot_counters(lot)
        after["unbundled"] += -qty if delta < 0 else qty
        after["missing"] += qty if delta < 0 else -qty
        return items, {"lotId": p["lotId"], "lot": after}, 200

    return run_write(ctx, plan)


def _bucket(bundles, statuses, field):
    return sum(b.get(field, 0) for b in bundles if b["status"] in statuses)


def stock(ctx):
    """Authoritative stock per lot, with every bucket separate (R1, R11)."""
    point_id = v.ident(ctx.payload, "pointId")
    point = get(f"POINT#{point_id}", "META")
    if not point:
        raise ApiError(404, "NOT_FOUND", "That collection point does not exist.")
    lots = query(f"POINT#{point_id}", "LOT#")
    bundles = scan("BUNDLE", pointId=point_id)
    rows = []
    for lot in lots:
        mine = [b for b in bundles if b["lotId"] == lot["id"]]
        rows.append({
            "lotId": lot["id"], "category": lot["category"], "sizeBand": lot["sizeBand"], "grade": lot["grade"],
            "received": lot["received"], "unbundled": lot["unbundled"], "quarantined": lot["quarantined"],
            "missing": lot["missing"],
            "bundledAtPoint": _bucket(mine, LIVE_AT_POINT, "qty"),
            "inTransit": _bucket(mine, IN_TRANSIT, "qtyPickedUp"),
            "delivered": _bucket(mine, DELIVERED, "qtyDelivered"),
            "rejectedOrUnaccounted": sum(
                b.get("qtyRejected", 0) + b.get("qtyUnaccounted", 0) for b in mine if b["status"] in DELIVERED
            ),
        })
    waiting = [
        {"bundleId": b["id"], "status": b["status"], "qty": b["qty"], "toName": b["toName"]}
        for b in bundles if b["status"] in LIVE_AT_POINT
    ]
    return 200, {"point": {"id": point_id, "name": point["name"], "locality": point["locality"]},
                 "lots": rows, "waiting": waiting}


def _coarse(place, ctx):
    row = {k: place[k] for k in ("id", "name", "locality", "lat", "lon")}
    if ctx.role != "COORDINATOR":  # exact coordinates are for coordinators only
        row["lat"], row["lon"] = round(row["lat"], 2), round(row["lon"], 2)
    return row


def directory(ctx):
    points = [_coarse(p, ctx) for p in scan("POINT")]
    shelters = [_coarse(s, ctx) for s in scan("SHELTER")]
    return 200, {"points": sorted(points, key=lambda x: x["id"]), "shelters": sorted(shelters, key=lambda x: x["id"])}
