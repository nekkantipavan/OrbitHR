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
        assert set(Employment.objects.values_list("default_shift", flat=True)) == {"SS", "MS", "GS"}


def test_seed_demo_unknown_tenant():
    with pytest.raises(CommandError):
        call_command("seed_demo", "nosuch")
