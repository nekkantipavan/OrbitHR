import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import Tenant
from apps.org.models import Designation, LegalEntity, OrgUnit, Plant
from common.tenancy import tenant_context

PASSWORD = "correct-horse-battery"


@pytest.fixture
def acme(db):
    return Tenant.objects.create(code="acme", name="Acme Industries")


@pytest.fixture
def globex(db):
    return Tenant.objects.create(code="globex", name="Globex Works")


def make_user(tenant, username="hr", password=PASSWORD):
    with tenant_context(tenant.id):
        return User.objects.create_user(tenant, username, password)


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
