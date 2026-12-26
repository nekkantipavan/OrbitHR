import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import Tenant
from apps.org.models import Designation, LegalEntity, OrgUnit, Plant
from common.tenancy import tenant_context

PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def field_encryption_key(settings):
    """Django switches DEBUG off in tests, so give every test its own key, as a real server has."""
    from cryptography.fernet import Fernet

    from common import crypto

    settings.FIELD_ENCRYPTION_KEYS = [Fernet.generate_key().decode()]
    crypto.reset()
    yield
    crypto.reset()


@pytest.fixture
def acme(db):
    return Tenant.objects.create(code="acme", name="Acme Industries")


@pytest.fixture
def globex(db):
    return Tenant.objects.create(code="globex", name="Globex Works")


def make_user(tenant, username="hr", password=PASSWORD, roles=("hr_admin",)):
    """A login in `tenant`. By default it is an HR administrator; pass roles=() for no access."""
    from apps.accounts import services as access

    with tenant_context(tenant.id):
        user = User.objects.create_user(tenant, username, password)
        access.ensure_system_roles()
        for code in roles:
            access.grant_role(user, code)
        return user


def make_org(tenant):
    """A minimal org structure for `tenant`: returns (plant, department, designation)."""
    with tenant_context(tenant.id):
        entity = LegalEntity.objects.create(name=f"{tenant.name} Pvt Ltd")
        plant = Plant.objects.create(legal_entity=entity, code="P1", name="Main Plant", state="Telangana")
        dept = OrgUnit.objects.create(plant=plant, kind=OrgUnit.Kind.DEPARTMENT, code="PRD", name="Production")
        designation = Designation.objects.create(name="Machine Operator")
    return plant, dept, designation


def logged_in_client(tenant, username="hr", password=PASSWORD):
    client = APIClient()
    response = client.post(
        "/api/v1/auth/login", {"tenant": tenant.code, "username": username, "password": password}, format="json"
    )
    assert response.status_code == 200, response.content
    return client
