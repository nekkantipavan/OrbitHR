import pytest
from rest_framework.test import APIClient

from apps.core.models import Tenant

from .conftest import PASSWORD, logged_in_client, make_user

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login"


def login(client, tenant="acme", username="hr", password=PASSWORD):
    return client.post(LOGIN, {"tenant": tenant, "username": username, "password": password}, format="json")


def test_login_returns_the_user_and_company(acme):
    make_user(acme)
    response = login(APIClient())
    assert response.status_code == 200
    assert response.json()["username"] == "hr"
    assert response.json()["tenant"]["code"] == "acme"


def test_me_works_after_login_and_not_before(acme):
    make_user(acme)
    assert APIClient().get("/api/v1/auth/me").status_code == 403
    client = logged_in_client(acme)
    assert client.get("/api/v1/auth/me").json()["username"] == "hr"


def test_wrong_password_unknown_user_and_unknown_company_look_identical(acme):
    make_user(acme)
    bodies = [
        login(APIClient(), password="nope-nope-nope"),
        login(APIClient(), username="ghost"),
        login(APIClient(), tenant="nosuch"),
    ]
    assert [r.status_code for r in bodies] == [401, 401, 401]
    assert len({r.content for r in bodies}) == 1


def test_suspended_company_cannot_log_in(acme):
    make_user(acme)
    Tenant.objects.filter(pk=acme.pk).update(status=Tenant.Status.SUSPENDED)
    assert login(APIClient()).status_code == 401


def test_company_code_is_case_insensitive(acme):
    make_user(acme)
    assert login(APIClient(), tenant=" ACME ").status_code == 200


def test_inactive_user_cannot_log_in(acme):
    user = make_user(acme)
    from common.tenancy import tenant_context

    with tenant_context(acme.id):
        user.is_active = False
        user.save()
    assert login(APIClient()).status_code == 401


def test_same_username_in_two_companies_are_separate_logins(acme, globex):
    make_user(acme, "hr", "acme-password-123")
    make_user(globex, "hr", "globex-password-123")
    assert login(APIClient(), "acme", "hr", "acme-password-123").status_code == 200
    assert login(APIClient(), "globex", "hr", "globex-password-123").status_code == 200
    assert login(APIClient(), "acme", "hr", "globex-password-123").status_code == 401


def test_logout_ends_the_session(acme):
    make_user(acme)
    client = logged_in_client(acme)
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 403


def test_login_requires_a_csrf_token(acme):
    make_user(acme)
    client = APIClient(enforce_csrf_checks=True)
    assert login(client).status_code == 403
    client.get("/api/v1/auth/csrf")
    token = client.cookies["csrftoken"].value
    response = client.post(
        LOGIN,
        {"tenant": "acme", "username": "hr", "password": PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 200
