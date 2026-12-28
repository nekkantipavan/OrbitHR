"""Two-step sign-in with an authenticator app: set up, enforced at login, switched off with password and code."""

import pytest
from rest_framework.test import APIClient

from apps.accounts import totp

from .conftest import PASSWORD, logged_in_client, make_user

pytestmark = pytest.mark.django_db

AUTH = "/api/v1/auth"


def sign_in(acme, **extra):
    client = APIClient()
    body = {"tenant": acme.code, "username": "hr", "password": PASSWORD, **extra}
    return client, client.post(f"{AUTH}/login", body, format="json")


def test_totp_matches_the_published_rfc_6238_vectors():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # ASCII "12345678901234567890", base32
    assert totp.code_at(secret, 59) == "287082"
    assert totp.code_at(secret, 1111111109) == "081804"
    assert totp.code_at(secret, 20000000000) == "353130"


def test_setup_enable_login_and_disable(acme):
    make_user(acme)
    hr = logged_in_client(acme)
    setup = hr.post(f"{AUTH}/mfa/setup").json()
    secret = setup["secret"]
    assert setup["uri"].startswith("otpauth://totp/") and secret in setup["uri"]
    assert sign_in(acme)[1].status_code == 200  # not enforced until enabled

    assert hr.post(f"{AUTH}/mfa/enable", {"code": "000000"}, format="json").status_code == 400
    assert hr.post(f"{AUTH}/mfa/enable", {"code": totp.code_at(secret, offset=-1)}, format="json").status_code == 204
    assert hr.get(f"{AUTH}/me").json()["mfa_enabled"] is True

    _, missing = sign_in(acme)
    assert missing.status_code == 401 and missing.json()["mfa_required"] is True
    assert sign_in(acme, code="123456")[1].status_code == 401
    ok_client, ok = sign_in(acme, code=totp.code_at(secret))
    assert ok.status_code == 200
    assert sign_in(acme, code=totp.code_at(secret))[1].status_code == 401  # a spent code cannot be reused

    assert (
        hr.post(
            f"{AUTH}/mfa/disable", {"password": "wrong", "code": totp.code_at(secret, offset=1)}, format="json"
        ).status_code
        == 400
    )
    assert hr.post(f"{AUTH}/mfa/disable", {"password": PASSWORD, "code": "000000"}, format="json").status_code == 400
    # codes up to the one used at login are spent, so the next step's code is the one that works
    assert (
        hr.post(
            f"{AUTH}/mfa/disable", {"password": PASSWORD, "code": totp.code_at(secret, offset=1)}, format="json"
        ).status_code
        == 204
    )
    assert sign_in(acme)[1].status_code == 200
    assert ok_client.get(f"{AUTH}/me").json()["mfa_enabled"] is False
