"""Coordinator exception queue (R12). Exceptions have deterministic ids so duplicates collapse."""
from . import validate as v
from .common import ApiError, get, iso, now, run_write, scan, t_put, t_update

SEVERITY_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


def exception_item(kind, ref, severity, summary, options=None, **refs):
    """Build an OPEN exception item. `ref` makes the id deterministic."""
    exc_id = f"{kind}-{ref}"
    ts = now()
    item = {
        "pk": f"EXC#{exc_id}", "sk": "META", "entity": "EXC", "id": exc_id, "type": kind, "severity": severity,
        "summary": summary, "options": options or [], "status": "OPEN", "openedAt": iso(ts),
        "gsi1pk": "EXC_OPEN", "gsi1sk": f"{SEVERITY_RANK[severity]}#{ts}#{exc_id}",
    }
    item.update(refs)
    return item


def put_exception(**kwargs):
    return t_put(exception_item(**kwargs))


def list_exceptions(ctx):
    p = ctx.payload
    status = v.choice(p, "status", ("OPEN", "RESOLVED"), required=False, default="OPEN")
    filters = {"status": status}
    for name in ("requestId", "bundleId", "shelterId", "pointId"):
        if p.get(name) is not None:
            filters[name] = v.ident(p, name)
    rows = scan("EXC", **filters)
    rows.sort(key=lambda e: (SEVERITY_RANK.get(e["severity"], 3), e["openedAt"], e["id"]))
    for row in rows:
        row.pop("gsi1pk", None)
        row.pop("gsi1sk", None)
        row.pop("pk", None)
        row.pop("sk", None)
    return 200, {"exceptions": rows, "count": len(rows)}


def resolve_exception(ctx):
    p = ctx.payload
    exc_id = v.text(p, "exceptionId", 140, required=True)
    note = v.text(p, "note", 200, required=True)
    pk = f"EXC#{exc_id}"

    def plan():
        exc = get(pk, "META")
        if not exc:
            raise ApiError(404, "NOT_FOUND", "That exception does not exist.")
        if exc["status"] != "OPEN":
            raise ApiError(409, "ALREADY_RESOLVED", "This exception is already resolved.", {"status": exc["status"]})
        update = (
            "SET #status = :resolved, #note = :note, #resolvedBy = :by, #resolvedAt = :at "
            "REMOVE #gsi1pk, #gsi1sk"
        )
        items = [
            t_update(pk, "META", update, "#status = :open", resolved="RESOLVED", note=note, by=ctx.actor_id,
                     at=iso(now()), open="OPEN"),
            ctx.event(pk, "RESOLVE_EXCEPTION", note=note),
        ]
        return items, {"exceptionId": exc_id, "status": "RESOLVED"}, 200

    return run_write(ctx, plan)
