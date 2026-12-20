"""Action registry and the legacy role table (research section 17.1).

Authorization is decided by Cedar (backend/authz.py, policies/). This table no longer grants or denies
anything at request time. It is kept as (1) the list of known actions and which of them are writes, and
(2) the reference the tests use to prove the Cedar policies are never more permissive than it was.
The in-action ownership checks (own_shelter, holder checks) remain as a second line of defence.
"""
from .common import ApiError

OP, SH, VOL, CO = "OPERATOR", "SHELTER", "VOLUNTEER", "COORDINATOR"
ALL = {OP, SH, VOL, CO}

WRITE_ROLES = {
    "createPoint": {CO},
    "createShelter": {CO},
    "receive": {OP, CO},
    "quarantine": {OP, CO},
    "adjust": {OP, CO},
    "createRequest": {SH, CO},
    "editRequest": {SH, CO},
    "evaluateRequest": {CO},
    "allocate": {CO},
    "dissolve": {CO},
    "claim": {VOL},
    "release": {VOL, CO},
    "confirmPickup": {OP, VOL, CO},
    "cannotContinue": {VOL, CO},
    "confirmDelivery": {SH, VOL, CO},
    "resolveException": {CO},
}

READ_ROLES = {
    "ping": ALL,
    "directory": ALL,
    "stock": {OP, CO},
    "openBundles": ALL,
    "myRun": {VOL, CO},
    "shelterView": {SH, CO},
    "requestHistory": {SH, CO},
    "proposals": {CO},
    "exceptions": {CO, OP},
    "conservation": {CO, OP},
    "bundle": ALL,
    "trace": {CO, OP},
}

ACTION_ROLES = {**WRITE_ROLES, **READ_ROLES}


def own_shelter(ctx, shelter_id):
    if ctx.role == SH and ctx.actor_id != shelter_id:
        raise ApiError(403, "FORBIDDEN", "A shelter can only act on its own requests.")
