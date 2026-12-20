"""Cedar authorization for every request (engine: Cedar via the community `cedarpy` binding).

Flow for each action: trusted principal (from the verified session, see identity.py) -> resource entity
built from the DATABASE record the action targets -> Cedar `is_authorized` against policies/ with the
schema -> Allow proceeds to the business logic, anything else is a 403. Fail closed: a missing policy
file, a schema violation, an engine error or any non-Allow result denies the request.

The browser never supplies ownership: it only names the resource id; who owns that resource comes
from the stored record. Cedar authorizes; it does not authenticate (identity.py does that for the demo).
"""
import threading
from pathlib import Path

from cedarpy import PolicySet, Schema, is_authorized, validate_policies

from . import validate as v
from .common import ApiError, get, log, query

POLICY_DIR = Path(__file__).resolve().parent.parent / "policies"
POLICY_FILE, SCHEMA_FILE = "blanket_run.cedar", "blanket_run.cedarschema"

ROLE_PHRASE = {"COORDINATOR": "a coordinator", "VOLUNTEER": "a volunteer", "OPERATOR": "collection-point staff",
               "SHELTER": "shelter staff"}
PRINCIPAL_TYPES = {"COORDINATOR": "Coordinator", "VOLUNTEER": "Volunteer", "OPERATOR": "PointStaff",
                   "SHELTER": "ShelterStaff"}

# action -> resource kind
PLATFORM = ("createPoint", "createShelter", "evaluateRequest", "allocate", "dissolve", "resolveException",
            "proposals", "exceptions", "conservation", "trace", "directory", "openBundles", "myRun")
RESOURCE_KIND = {
    **{name: "Platform" for name in PLATFORM},
    "receive": "Point", "stock": "Point",
    "quarantine": "Lot", "adjust": "Lot",
    "createRequest": "Shelter", "shelterView": "Shelter", "requestHistory": "Shelter",
    "editRequest": "Request",
    "claim": "Bundle", "release": "Bundle", "confirmPickup": "Bundle", "cannotContinue": "Bundle",
    "confirmDelivery": "Bundle", "bundle": "Bundle",
}
NEEDS_CLAIMANTS = ("release", "confirmPickup")


def ref(kind, ident):
    return {"__entity": {"type": kind, "id": ident}}


def entity(kind, ident, attrs=None):
    return {"uid": {"type": kind, "id": ident}, "attrs": attrs or {}, "parents": []}


class Authorizer:
    """Holds parsed policies and schema. Constructing it with bad text raises, so a broken policy
    set can never be silently replaced by something permissive."""

    def __init__(self, policies_text, schema_text):
        report = validate_policies(policies_text, schema_text)  # a policy the schema rejects must not load
        if not report.validation_passed:
            raise ValueError(f"Cedar policies do not match the schema: {report.errors}")
        self.policies = PolicySet.from_str(policies_text)
        self.schema = Schema.from_str(schema_text)

    @classmethod
    def from_directory(cls, directory=POLICY_DIR):
        directory = Path(directory)
        return cls((directory / POLICY_FILE).read_text(encoding="utf-8"),
                   (directory / SCHEMA_FILE).read_text(encoding="utf-8"))

    def decide(self, principal, action, resource, entities):
        """Return (allowed, [policy ids that decided]). Only an explicit Allow is allowed."""
        request = {"principal": f'{principal[0]}::"{principal[1]}"', "action": f'Action::"{action}"',
                   "resource": f'{resource[0]}::"{resource[1]}"', "context": {}}
        result = is_authorized(request, self.policies, entities, self.schema)
        diag = result.diagnostics
        names = diag.id_annotations_by_reason or {}
        reasons = [str(names.get(r, r)) if isinstance(names, dict) else str(r) for r in (diag.reasons or [])]
        if diag.errors:
            return False, [f"error:{e}" for e in diag.errors]
        return result.allowed, reasons


_authorizer = None
_lock = threading.Lock()


def get_authorizer():
    global _authorizer
    with _lock:
        if _authorizer is None:
            _authorizer = Authorizer.from_directory()
        return _authorizer


def set_authorizer(authorizer):
    """Swap the engine (tests only). Pass None to reload from policies/."""
    global _authorizer
    with _lock:
        _authorizer = authorizer


# ------------------------------------------------------------------ building the Cedar request
def principal_entity(actor):
    kind = PRINCIPAL_TYPES.get(actor.get("role"))
    if kind is None or not isinstance(actor.get("id"), str):
        raise ValueError("unknown principal")
    scope = actor.get("scope") or {}
    attrs = {}
    if kind == "PointStaff" and scope.get("pointId"):
        attrs["point"] = ref("Point", scope["pointId"])
    if kind == "ShelterStaff" and scope.get("shelterId"):
        attrs["shelter"] = ref("Shelter", scope["shelterId"])
    return (kind, actor["id"]), entity(kind, actor["id"], attrs)


def _bundle_entity(payload, action):
    bundle_id = v.ident(payload, "bundleId")
    record = get(f"BUNDLE#{bundle_id}", "META")
    attrs = {"claimants": []}
    if record:
        if record.get("pointId"):
            attrs["point"] = ref("Point", record["pointId"])
        if record.get("shelterId"):
            attrs["shelter"] = ref("Shelter", record["shelterId"])
        if record.get("reservedBy"):
            attrs["holder"] = ref("Volunteer", record["reservedBy"])
        if action in NEEDS_CLAIMANTS:
            held = {r["volunteerId"] for r in query(f"BUNDLE#{bundle_id}", "RES#") if r.get("volunteerId")}
            attrs["claimants"] = [ref("Volunteer", vid) for vid in sorted(held)]
    return [("Bundle", bundle_id), entity("Bundle", bundle_id, attrs)]


def _lot_entity(payload):
    point_id, lot_id = v.ident(payload, "pointId"), v.ident(payload, "lotId")
    record = get(f"POINT#{point_id}", f"LOT#{lot_id}")
    attrs = {"point": ref("Point", point_id)} if record else {}
    key = f"{point_id}:{lot_id}"
    return [("Lot", key), entity("Lot", key, attrs)]


def _request_entity(payload):
    shelter_id, request_id = v.ident(payload, "shelterId"), v.ident(payload, "requestId")
    record = get(f"SHELTER#{shelter_id}", f"REQ#{request_id}")
    attrs = {"shelter": ref("Shelter", shelter_id)} if record else {}
    key = f"{shelter_id}:{request_id}"
    return [("Request", key), entity("Request", key, attrs)]


def resource_entity(action, payload):
    """Resource uid and entity, from the stored record where the action targets one."""
    kind = RESOURCE_KIND[action]
    if kind == "Platform":
        return [("Platform", "blanket-run"), entity("Platform", "blanket-run")]
    if kind == "Point":
        point_id = v.ident(payload, "pointId")
        return [("Point", point_id), entity("Point", point_id)]
    if kind == "Shelter":
        shelter_id = v.ident(payload, "shelterId")
        return [("Shelter", shelter_id), entity("Shelter", shelter_id)]
    if kind == "Lot":
        return _lot_entity(payload)
    if kind == "Request":
        return _request_entity(payload)
    return _bundle_entity(payload, action)


# ------------------------------------------------------------------ enforcement
def authorize(ctx):
    """Evaluate Cedar for this request. Returns the decision summary or raises 403 (never fails open)."""
    action = ctx.action
    try:
        principal_uid, principal = principal_entity(ctx.actor)
        resource_uid, resource = resource_entity(action, ctx.payload)
        allowed, reasons = get_authorizer().decide(principal_uid, action, resource_uid, [principal, resource])
    except ApiError:
        raise  # input validation (400) happens before anything is decided
    except Exception as err:  # engine, policy, schema or database trouble: deny
        log("AUTHZ_ERROR", action=action, actor=ctx.actor_id, error=type(err).__name__)
        raise ApiError(403, "FORBIDDEN", "This request could not be authorized, so it was not allowed.") from err
    summary = {"engine": "Cedar", "decision": "Allow" if allowed else "Deny", "policies": reasons}
    ctx.authz = summary
    if not allowed:
        log("AUTHZ_DENY", action=action, actor=ctx.actor_id, role=ctx.role, policies=reasons)
        raise ApiError(403, "FORBIDDEN", f"Not allowed: no Cedar policy permits {ROLE_PHRASE.get(ctx.role, ctx.role.lower())} to {action} this.")
    return summary
