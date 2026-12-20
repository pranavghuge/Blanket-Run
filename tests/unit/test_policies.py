"""Cedar policy set: validates against the schema, is default-deny, and is never more permissive than
the permission table it replaced. These tests run the real Cedar engine (no database)."""
import pytest
from cedarpy import validate_policies

from backend import authz, perms
from backend.authz import PRINCIPAL_TYPES, RESOURCE_KIND, Authorizer, entity, ref

POLICIES = (authz.POLICY_DIR / authz.POLICY_FILE).read_text(encoding="utf-8")
SCHEMA = (authz.POLICY_DIR / authz.SCHEMA_FILE).read_text(encoding="utf-8")
ENGINE = Authorizer(POLICIES, SCHEMA)

ROLES = tuple(PRINCIPAL_TYPES)


def principal(role, pid="P1"):
    actor = {"id": pid, "role": role, "scope": {"pointId": "CP", "shelterId": "SH"}}
    return authz.principal_entity(actor)


def owned_resource(action, holder=None):
    """A resource that belongs to the test principals above (point CP, shelter SH, holder V-own)."""
    kind = RESOURCE_KIND[action]
    own = {"point": ref("Point", "CP"), "shelter": ref("Shelter", "SH")}
    if kind == "Platform":
        return ("Platform", "x"), entity("Platform", "x")
    if kind == "Point":
        return ("Point", "CP"), entity("Point", "CP")
    if kind == "Shelter":
        return ("Shelter", "SH"), entity("Shelter", "SH")
    if kind == "Lot":
        return ("Lot", "CP:L"), entity("Lot", "CP:L", {"point": own["point"]})
    if kind == "Request":
        return ("Request", "SH:R"), entity("Request", "SH:R", {"shelter": own["shelter"]})
    attrs = {**own, "claimants": [ref("Volunteer", "V-own")]}
    if holder:
        attrs["holder"] = ref("Volunteer", holder)
    return ("Bundle", "B"), entity("Bundle", "B", attrs)


def decide(role, action, pid="P1", holder=None):
    p_uid, p_ent = principal(role, pid)
    r_uid, r_ent = owned_resource(action, holder)
    return ENGINE.decide(p_uid, action, r_uid, [p_ent, r_ent])[0]


def test_policies_validate_against_the_schema():
    result = validate_policies(POLICIES, SCHEMA)
    assert result.validation_passed and not result.errors


def test_every_application_action_has_a_resource_kind_in_the_schema():
    assert set(RESOURCE_KIND) == set(perms.ACTION_ROLES) - {"ping"}
    for action in RESOURCE_KIND:
        assert action in SCHEMA


@pytest.mark.parametrize("action", sorted(RESOURCE_KIND))
@pytest.mark.parametrize("role", ROLES)
def test_cedar_is_never_more_permissive_than_the_old_role_table(role, action):
    """Even on a resource the principal owns, Cedar only allows what the role table allowed."""
    holder = "V-own" if role == "VOLUNTEER" else None
    if decide(role, action, pid="V-own" if role == "VOLUNTEER" else "P1", holder=holder):
        assert role in perms.ACTION_ROLES[action], f"{role} may {action} in Cedar but not in the old table"


@pytest.mark.parametrize("action", sorted(RESOURCE_KIND))
@pytest.mark.parametrize("role", ROLES)
def test_cedar_allows_what_the_role_table_allowed_on_an_owned_resource(role, action):
    """No role loses a capability the old table gave it on a resource it owns."""
    holder = "V-own" if role == "VOLUNTEER" else None
    allowed = decide(role, action, pid="V-own" if role == "VOLUNTEER" else "P1", holder=holder)
    if role in perms.ACTION_ROLES[action]:
        assert allowed, f"{role} should be able to {action} their own resource"


def test_an_unknown_action_or_principal_type_is_denied_by_default():
    p_uid, p_ent = principal("COORDINATOR")
    r_uid, r_ent = owned_resource("allocate")
    assert not ENGINE.decide(p_uid, "launchRockets", r_uid, [p_ent, r_ent])[0]
    ghost = entity("Ghost", "G")
    assert not ENGINE.decide(("Ghost", "G"), "allocate", r_uid, [ghost, r_ent])[0]


def test_a_schema_violating_entity_is_not_allowed():
    p_uid, p_ent = principal("COORDINATOR")
    bad_resource = entity("Bundle", "B", {"holder": "V1"})   # holder must be a Volunteer reference
    allowed, _ = ENGINE.decide(p_uid, "release", ("Bundle", "B"), [p_ent, bad_resource])
    assert not allowed


def test_forbid_rules_name_themselves_in_the_decision():
    p_uid, p_ent = principal("VOLUNTEER")
    r_uid, r_ent = owned_resource("allocate")
    allowed, reasons = ENGINE.decide(p_uid, "allocate", r_uid, [p_ent, r_ent])
    assert not allowed and "forbid-privileged-actions-unless-coordinator" in reasons


def test_a_broken_policy_set_cannot_be_loaded():
    with pytest.raises(Exception):
        Authorizer("permit(principal, action, resource", SCHEMA)
    with pytest.raises(Exception):
        Authorizer(POLICIES, "this is not a schema")


def test_staff_can_view_only_bundles_at_their_own_point_or_shelter():
    own, other = owned_resource("bundle"), ("Bundle", "B2")
    other_ent = entity("Bundle", "B2", {"point": ref("Point", "CP-other"), "shelter": ref("Shelter", "SH-other"),
                                        "claimants": []})
    for role in ("OPERATOR", "SHELTER"):
        p_uid, p_ent = principal(role)
        assert ENGINE.decide(p_uid, "bundle", own[0], [p_ent, own[1]])[0]
        assert not ENGINE.decide(p_uid, "bundle", other, [p_ent, other_ent])[0]


def test_a_policy_the_schema_rejects_does_not_load():
    with pytest.raises(ValueError):
        Authorizer('permit(principal is Volunteer, action == Action::"claim", resource is Bundle) '
                   'when { resource.nonexistent == 1 };', SCHEMA)


def test_newline_suffixed_ids_are_refused():
    from backend import validate as v

    assert v.ID_RE.match("CP-A") and not v.ID_RE.match("CP-A\n")
