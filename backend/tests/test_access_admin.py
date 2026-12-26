import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import AuditLog
from common.tenancy import tenant_context

from .conftest import PASSWORD, logged_in_client, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"
STRONG = "Plant-Floor-2026!"


@pytest.fixture
def admin(acme):
    make_user(acme)  # 'hr', an administrator (holds access.manage)
    return logged_in_client(acme)


def test_only_people_who_manage_access_can_see_or_change_users(acme, admin):
    make_user(acme, "viewer1", roles=("viewer",))
    client = logged_in_client(acme, "viewer1")
    for url in ("users", "permissions", "roles"):
        assert client.get(f"{API}/{url}").status_code == 403
    assert client.post(f"{API}/users", {"username": "x", "password": STRONG}, format="json").status_code == 403


def test_the_permission_catalogue_lists_every_permission_with_its_words(admin):
    rows = admin.get(f"{API}/permissions").json()
    by_key = {r["key"]: r["description"] for r in rows}
    assert by_key["payroll.approve"] == "Approve payroll runs" and "access.manage" in by_key


def test_creating_a_user_with_roles_and_logging_in_as_them(acme, admin):
    made = admin.post(
        f"{API}/users",
        {"username": "asha", "email": "asha@example.com", "password": STRONG, "roles": ["viewer"]},
        format="json",
    )
    assert made.status_code == 201
    body = made.json()
    assert body["username"] == "asha" and body["roles"] == ["viewer"] and "password" not in body
    assert admin.post(f"{API}/users", {"username": "asha", "password": STRONG}, format="json").status_code == 400
    assert admin.post(f"{API}/users", {"username": "weak", "password": "short"}, format="json").status_code == 400
    assert (
        admin.post(f"{API}/users", {"username": "b", "password": STRONG, "roles": ["nope"]}, format="json").status_code
        == 400
    )

    client = logged_in_client(acme, "asha", STRONG)
    assert client.get(f"{API}/auth/me").json()["permissions"]
    assert [u["username"] for u in admin.get(f"{API}/users").json()] == ["asha", "hr"]
    with tenant_context(acme.id):
        entry = AuditLog.objects.get(action="access.user.create")
        assert STRONG not in str(entry.changes)


def test_changing_roles_and_switching_a_user_off_ends_their_access(acme, admin):
    uid = admin.post(
        f"{API}/users", {"username": "asha", "password": STRONG, "roles": ["viewer"]}, format="json"
    ).json()["id"]
    assert admin.patch(f"{API}/users/{uid}", {"roles": ["hr_admin"]}, format="json").json()["roles"] == ["hr_admin"]
    asha = logged_in_client(acme, "asha", STRONG)
    assert asha.get(f"{API}/users").status_code == 200  # now an administrator

    assert admin.patch(f"{API}/users/{uid}", {"is_active": False}, format="json").json()["is_active"] is False
    assert asha.get(f"{API}/auth/me").status_code in (401, 403)  # the open session stops working
    login = APIClient().post(
        f"{API}/auth/login", {"tenant": acme.code, "username": "asha", "password": STRONG}, format="json"
    )
    assert login.status_code in (400, 401, 403)


def test_an_administrator_cannot_lock_everyone_out(acme, admin):
    with tenant_context(acme.id):
        me = User.objects.get(username="hr")
    assert admin.patch(f"{API}/users/{me.id}", {"is_active": False}, format="json").status_code == 400
    assert admin.patch(f"{API}/users/{me.id}", {"roles": ["viewer"]}, format="json").status_code == 400
    # with a second administrator, the first may step down
    other = admin.post(f"{API}/users", {"username": "boss", "password": STRONG, "roles": ["hr_admin"]}, format="json")
    assert other.status_code == 201
    assert admin.patch(f"{API}/users/{me.id}", {"roles": ["viewer"]}, format="json").status_code == 200


def test_resetting_a_password(acme, admin):
    uid = admin.post(
        f"{API}/users", {"username": "asha", "password": STRONG, "roles": ["viewer"]}, format="json"
    ).json()["id"]
    assert admin.post(f"{API}/users/{uid}/password", {"password": "short"}, format="json").status_code == 400
    assert (
        admin.post(f"{API}/users/{uid}/password", {"password": "New-Strong-Pass-77"}, format="json").status_code == 204
    )
    assert logged_in_client(acme, "asha", "New-Strong-Pass-77").get(f"{API}/auth/me").status_code == 200


def test_custom_roles_can_be_built_changed_and_removed_but_system_roles_cannot(acme, admin):
    made = admin.post(
        f"{API}/roles", {"name": "Payroll clerk", "permissions": ["payroll.view", "people.view"]}, format="json"
    )
    assert made.status_code == 201
    role = made.json()
    assert (
        role["code"] == "payroll-clerk"
        and role["permissions"] == ["payroll.view", "people.view"]
        and not role["is_system"]
    )
    assert admin.post(f"{API}/roles", {"name": "Payroll clerk", "permissions": []}, format="json").status_code == 400
    assert admin.post(f"{API}/roles", {"name": "Bad", "permissions": ["nope.nope"]}, format="json").status_code == 400

    changed = admin.patch(f"{API}/roles/{role['id']}", {"permissions": ["payroll.view"]}, format="json")
    assert changed.json()["permissions"] == ["payroll.view"]

    uid = admin.post(
        f"{API}/users", {"username": "cl", "password": STRONG, "roles": ["payroll-clerk"]}, format="json"
    ).json()["id"]
    assert admin.delete(f"{API}/roles/{role['id']}").status_code == 400  # still held by someone
    admin.patch(f"{API}/users/{uid}", {"roles": []}, format="json")
    assert admin.delete(f"{API}/roles/{role['id']}").status_code == 204

    system = next(r for r in admin.get(f"{API}/roles").json() if r["code"] == "viewer")
    assert admin.patch(f"{API}/roles/{system['id']}", {"permissions": []}, format="json").status_code == 400
    assert admin.delete(f"{API}/roles/{system['id']}").status_code == 400


def test_users_of_another_company_are_invisible(acme, admin):
    from apps.core.models import Tenant

    other = Tenant.objects.create(code="globex", name="Globex")
    make_user(other, "hr")
    names = [u["username"] for u in admin.get(f"{API}/users").json()]
    assert names == ["hr"]
    with tenant_context(other.id):
        gid = User.objects.get(username="hr").id
    assert admin.get(f"{API}/users/{gid}").status_code == 404
    assert PASSWORD  # conftest default password is only used by make_user
