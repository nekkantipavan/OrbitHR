import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.accounts.models import User
from apps.core.models import Tenant
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

pytestmark = pytest.mark.django_db


def test_create_tenant_makes_a_company_and_a_working_admin():
    call_command("create_tenant", "Zenith", "Zenith Auto", "--admin", "boss", "--password", "a-long-secret-123")
    tenant = Tenant.objects.get(code="zenith")
    with tenant_context(tenant.id):
        assert User.objects.get(username="boss").check_password("a-long-secret-123")


def test_create_tenant_refuses_a_duplicate_code():
    call_command("create_tenant", "zenith", "Zenith", "--password", "a-long-secret-123")
    with pytest.raises(CommandError):
        call_command("create_tenant", "ZENITH", "Again", "--password", "a-long-secret-123")


def test_create_tenant_refuses_a_weak_password():
    with pytest.raises(CommandError):
        call_command("create_tenant", "zenith", "Zenith", "--password", "12345")
    assert not Tenant.objects.filter(code="zenith").exists()


def test_seed_demo_is_repeatable():
    call_command("create_tenant", "zenith", "Zenith", "--password", "a-long-secret-123")
    call_command("seed_demo", "zenith")
    call_command("seed_demo", "zenith")
    tenant = Tenant.objects.get(code="zenith")
    with tenant_context(tenant.id):
        assert Person.objects.count() == 40
        assert Employment.objects.filter(valid_to__isnull=True).count() == 40
        jobs = Employment.objects.filter(valid_to__isnull=True)
        assert jobs.filter(shift__code="GS").count() > 0
        assert jobs.filter(rotation_pattern__isnull=False).count() > 0
        assert not jobs.filter(shift__isnull=False, rotation_pattern__isnull=False).exists()


def test_a_new_company_starts_with_ss_ms_gs_and_a_weekly_swap():
    from apps.shifts.models import RotationPattern, Shift

    call_command("create_tenant", "zenith", "Zenith", "--password", "a-long-secret-123")
    with tenant_context(Tenant.objects.get(code="zenith").id):
        assert set(Shift.objects.values_list("code", flat=True)) == {"SS", "MS", "GS"}
        assert Shift.objects.get(code="SS").start_time is None  # times are never guessed
        assert [s.shift.code for s in RotationPattern.objects.get().steps.all()] == ["SS", "MS"]


def test_seed_demo_unknown_tenant():
    with pytest.raises(CommandError):
        call_command("seed_demo", "nosuch")


def test_grant_role_gives_an_existing_user_access():
    from rest_framework.test import APIClient

    call_command("create_tenant", "zenith", "Zenith", "--admin", "boss", "--password", "a-long-secret-123")
    tenant = Tenant.objects.get(code="zenith")
    with tenant_context(tenant.id):
        User.objects.create_user(tenant, "clerk", "another-secret-456")
    call_command("grant_role", "zenith", "clerk", "viewer")
    client = APIClient()
    client.post(
        "/api/v1/auth/login", {"tenant": "zenith", "username": "clerk", "password": "another-secret-456"}, format="json"
    )
    assert client.get("/api/v1/auth/me").json()["permissions"] == [
        "attendance.view",
        "leave.view",
        "org.view",
        "people.view",
        "roster.view",
        "shifts.view",
    ]


def test_grant_role_rejects_unknown_company_user_or_role():
    call_command("create_tenant", "zenith", "Zenith", "--admin", "boss", "--password", "a-long-secret-123")
    for args in (("nosuch", "boss", "viewer"), ("zenith", "ghost", "viewer"), ("zenith", "boss", "wizard")):
        with pytest.raises(CommandError):
            call_command("grant_role", *args)


def test_revoke_flag_removes_the_role():
    from apps.accounts import services as access

    call_command("create_tenant", "zenith", "Zenith", "--admin", "boss", "--password", "a-long-secret-123")
    call_command("grant_role", "zenith", "boss", "hr_admin", "--revoke")
    tenant = Tenant.objects.get(code="zenith")
    with tenant_context(tenant.id):
        assert access.permissions_for(User.objects.get(username="boss")) == set()
