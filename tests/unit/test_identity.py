"""Demonstration identity: signed sessions, expiry, tampering, login and the failed-attempt limit."""
import json
import os

import pytest

from backend import identity
from backend.common import ApiError

COORDINATOR = {"id": "CO-1", "role": "COORDINATOR", "scope": {}}


def test_a_minted_token_verifies_to_the_same_principal():
    token, _ = identity.mint(COORDINATOR)
    principal = identity.verify(token)
    assert (principal["id"], principal["role"]) == ("CO-1", "COORDINATOR")


@pytest.mark.parametrize("mutate", [
    lambda t: t[:-2] + ("AA" if not t.endswith("AA") else "BB"),   # signature changed
    lambda t: "x" + t,                                              # payload changed
    lambda t: t.split(".")[0],                                      # signature missing
    lambda t: "",                                                   # empty
    lambda t: "a.b.c",                                              # wrong shape
])
def test_a_tampered_or_malformed_token_is_rejected(mutate):
    token, _ = identity.mint(COORDINATOR)
    with pytest.raises(ApiError) as err:
        identity.verify(mutate(token))
    assert err.value.status == 401


def test_a_token_signed_with_another_secret_is_rejected(monkeypatch):
    token, _ = identity.mint(COORDINATOR)
    monkeypatch.setenv("BR_AUTH_SECRET", "a-completely-different-secret-value")
    with pytest.raises(ApiError) as err:
        identity.verify(token)
    assert err.value.status == 401


def test_an_expired_token_is_rejected():
    token, _ = identity.mint(COORDINATOR, ttl=60, now=1_000_000)
    assert identity.verify(token, now=1_000_030)["id"] == "CO-1"
    with pytest.raises(ApiError) as err:
        identity.verify(token, now=1_000_061)
    assert err.value.status == 401


def test_an_unknown_role_in_a_signed_token_is_rejected():
    token, _ = identity.mint({"id": "X", "role": "ADMIN", "scope": {}})
    with pytest.raises(ApiError) as err:
        identity.verify(token)
    assert err.value.status == 401


def test_missing_secret_fails_closed(monkeypatch):
    token, _ = identity.mint(COORDINATOR)
    monkeypatch.delenv("BR_AUTH_SECRET")
    for call in (lambda: identity.verify(token), lambda: identity.login("anything")):
        with pytest.raises(ApiError) as err:
            call()
        assert err.value.status == 401


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    rows = [{"id": "V1", "role": "VOLUNTEER", "name": "Volunteer 1", "scope": None,
             "codeMac": identity.code_mac("right-code-1")},
            {"id": "OP-A", "role": "OPERATOR", "name": "Point A", "scope": "CP-A",
             "codeMac": identity.code_mac("right-code-2")}]
    path = tmp_path / "accounts.json"
    path.write_text(json.dumps(rows), encoding="utf-8")
    monkeypatch.setenv("BR_DEMO_ACCOUNTS_FILE", str(path))
    identity.THROTTLE = identity.LoginThrottle()
    return path


def test_login_derives_principal_and_scope_from_the_server_side_account(accounts):
    token, _, principal = identity.login("right-code-2", "1.2.3.4")
    assert principal["scope"] == {"pointId": "CP-A"} and principal["role"] == "OPERATOR"
    assert identity.verify(token)["scope"] == {"pointId": "CP-A"}


@pytest.mark.parametrize("code", ["wrong", "", None, 12345, "x" * 500, ["right-code-1"]])
def test_a_wrong_or_malformed_code_is_401(accounts, code):
    with pytest.raises(ApiError) as err:
        identity.login(code, "1.2.3.4")
    assert err.value.status == 401


def test_repeated_wrong_codes_lock_the_source_out_even_for_the_right_code(accounts):
    for _ in range(identity.MAX_FAILURES):
        with pytest.raises(ApiError):
            identity.login("nope", "9.9.9.9", now=5000)
    with pytest.raises(ApiError) as err:
        identity.login("right-code-1", "9.9.9.9", now=5001)
    assert err.value.status == 429
    assert identity.login("right-code-1", "9.9.9.9", now=5000 + identity.LOCKOUT_SECONDS + 1)[2]["id"] == "V1"
    assert identity.login("right-code-1", "8.8.8.8", now=5001)[2]["id"] == "V1"  # another source is unaffected


def test_stored_account_data_never_contains_the_raw_code(accounts):
    assert "right-code-1" not in accounts.read_text(encoding="utf-8")


def test_no_accounts_file_means_nobody_can_log_in(monkeypatch, tmp_path):
    monkeypatch.setenv("BR_DEMO_ACCOUNTS_FILE", str(tmp_path / "missing.json"))
    with pytest.raises(ApiError) as err:
        identity.login("anything", "1.1.1.1")
    assert err.value.status == 401 and os.environ["BR_AUTH_SECRET"]


def test_a_non_ascii_signature_is_a_401_not_a_server_error():
    token, _ = identity.mint(COORDINATOR)
    body = token.split(".")[0]
    with pytest.raises(ApiError) as err:
        identity.verify(f"{body}.\u00e9\u00e9\u00e9")
    assert err.value.status == 401


def test_the_failed_login_table_stays_bounded():
    throttle = identity.LoginThrottle()
    for n in range(identity.MAX_TRACKED_SOURCES + 500):
        throttle.failed(f"src-{n}", now=1000 + n * 100)  # each earlier entry has expired by the next
    assert len(throttle._state) <= identity.MAX_TRACKED_SOURCES + 1
