import pytest
from rest_framework.test import APIClient

from apps.accounts import services as access
from apps.accounts.catalog import PERMISSIONS
from apps.accounts.models import Role
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db


def test_system_roles_exist_once_and_are_repeatable(acme):
    with tenant_context(acme.id):
        access.ensure_system_roles()
        access.ensure_system_roles()
        assert sorted(Role.objects.values_list("code", flat=True)) == ["hr_admin", "posh_committee", "viewer"]


def test_hr_admin_holds_every_permission_but_posh_and_viewer_only_views(acme):
    with tenant_context(acme.id):
        access.ensure_system_roles()
        admin = access.permissions_of_role("hr_admin")
        viewer = access.permissions_of_role("viewer")
    assert admin == set(PERMISSIONS) - {"posh.manage"}  # complaints are for the committee
    assert viewer == {"people.view", "org.view", "shifts.view", "roster.view", "attendance.view", "leave.view"}


def test_each_company_has_its_own_roles(acme, globex):
    for tenant in (acme, globex):
        with tenant_context(tenant.id):
            access.ensure_system_roles()
    with tenant_context(acme.id):
        assert Role.objects.count() == 3


def test_unknown_permission_is_refused(acme):
    with tenant_context(acme.id):
        access.ensure_system_roles()
        with pytest.raises(access.AccessError):
            access.set_role_permissions(Role.objects.get(code="viewer"), ["people.view", "nonsense.do"])


def test_unknown_role_cannot_be_granted(acme):
    user = make_user(acme, roles=())
    with tenant_context(acme.id), pytest.raises(access.AccessError):
        access.grant_role(user, "does_not_exist")


def test_user_with_no_role_can_sign_in_but_reach_nothing(acme):
    make_user(acme, roles=())
    client = logged_in_client(acme)
    assert client.get("/api/v1/auth/me").json()["permissions"] == []
    assert client.get("/api/v1/people").status_code == 403
    assert client.get("/api/v1/plants").status_code == 403
    assert client.get("/api/v1/audit-log").status_code == 403
    assert client.get("/api/v1/roles").status_code == 403


def test_me_lists_the_users_permissions(acme):
    make_user(acme, roles=("viewer",))
    permissions = logged_in_client(acme).get("/api/v1/auth/me").json()["permissions"]
    assert permissions == ["attendance.view", "leave.view", "org.view", "people.view", "roster.view", "shifts.view"]


def test_viewer_can_read_but_not_change(acme):
    make_org(acme)
    make_user(acme, roles=("viewer",))
    client = logged_in_client(acme)
    assert client.get("/api/v1/people").status_code == 200
    assert client.get("/api/v1/plants").status_code == 200
    body = {"employee_code": "E-1", "first_name": "Asha"}
    assert client.post("/api/v1/people", body, format="json").status_code == 403


def test_viewer_cannot_change_a_job(acme):
    make_org(acme)
    make_user(acme, "boss")
    admin = logged_in_client(acme, "boss")
    person = admin.post("/api/v1/people", {"employee_code": "E-1", "first_name": "Asha"}, format="json").json()
    make_user(acme, "view", roles=("viewer",))
    viewer = APIClient()
    viewer.post(
        "/api/v1/auth/login", {"tenant": "acme", "username": "view", "password": "correct-horse-battery"}, format="json"
    )
    response = viewer.post(f"/api/v1/people/{person['id']}/employment", {}, format="json")
    assert response.status_code == 403


def test_roles_endpoint_needs_access_manage_and_lists_permissions(acme):
    make_user(acme)
    roles = logged_in_client(acme).get("/api/v1/roles").json()
    by_code = {r["code"]: r for r in roles}
    assert by_code["viewer"]["permissions"] == [
        "attendance.view",
        "leave.view",
        "org.view",
        "people.view",
        "roster.view",
        "shifts.view",
    ]
    assert by_code["hr_admin"]["is_system"] is True


def test_permissions_do_not_leak_across_companies(acme, globex):
    make_user(acme, roles=("viewer",))
    make_user(globex, "hr")
    client = logged_in_client(acme)
    assert client.get("/api/v1/roles").status_code == 403


def test_deactivated_role_assignment_removes_access(acme):
    user = make_user(acme)
    client = logged_in_client(acme)
    assert client.get("/api/v1/people").status_code == 200
    with tenant_context(acme.id):
        access.revoke_role(user, "hr_admin")
    assert client.get("/api/v1/people").status_code == 403


def test_sync_roles_adds_new_permissions_to_existing_companies(acme):
    from django.core.management import call_command

    with tenant_context(acme.id):
        access.ensure_system_roles()
        Role.objects.get(code="hr_admin").grants.filter(permission="audit.view").delete()
        assert "audit.view" not in access.permissions_of_role("hr_admin")
    call_command("sync_roles")
    with tenant_context(acme.id):
        assert "audit.view" in access.permissions_of_role("hr_admin")
