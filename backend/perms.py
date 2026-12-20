"""Role permission table (research section 17.1). Enforced before any write.

The demo uses a role picker, so the actor id and role come from the client. This is
NOT authentication. "Own" checks (own shelter, own claim) are done in the actions.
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


def check(action, actor):
    if actor["role"] not in ACTION_ROLES[action]:
        raise ApiError(403, "FORBIDDEN", f"Role {actor['role']} may not do {action}.")


def own_shelter(ctx, shelter_id):
    if ctx.role == SH and ctx.actor_id != shelter_id:
        raise ApiError(403, "FORBIDDEN", "A shelter can only act on its own requests.")
