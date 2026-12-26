"""Tenant isolation is the property the whole product depends on, so it is tested at the
database level (raw SQL, no ORM filter to hide a missing one)."""

import pytest
from django.apps import apps
from django.db import ProgrammingError, connection, transaction

from apps.org.models import Designation
from apps.people.models import Person
from common.models import TenantModel
from common.tenancy import get_current_tenant_id, set_current_tenant, tenant_context

from .conftest import make_org

pytestmark = pytest.mark.django_db


def count_people_raw():
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM people_person")
        return cursor.fetchone()[0]


def test_a_tenant_sees_only_its_own_rows(acme, globex):
    with tenant_context(acme.id):
        Person.objects.create(employee_code="A-1", first_name="Asha")
    with tenant_context(globex.id):
        Person.objects.create(employee_code="G-1", first_name="Gopal")
        Person.objects.create(employee_code="G-2", first_name="Gita")

    with tenant_context(acme.id):
        assert [p.employee_code for p in Person.objects.all()] == ["A-1"]
        assert count_people_raw() == 1
    with tenant_context(globex.id):
        assert count_people_raw() == 2


def test_no_tenant_means_no_rows(acme):
    with tenant_context(acme.id):
        Person.objects.create(employee_code="A-1", first_name="Asha")
    set_current_tenant(None)
    assert count_people_raw() == 0
    assert Person.objects.count() == 0


def test_cannot_write_a_row_for_another_tenant(acme, globex):
    with tenant_context(acme.id):
        with pytest.raises(ProgrammingError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO org_designation (id, tenant_id, name, created_at, updated_at) "
                    "VALUES (gen_random_uuid(), %s, 'Spy', now(), now())",
                    [globex.id],
                )


def test_save_without_a_tenant_is_refused(db):
    set_current_tenant(None)
    with pytest.raises(RuntimeError, match="No tenant"):
        Designation.objects.create(name="Orphan")


def test_tenant_context_restores_the_previous_tenant(acme, globex):
    with tenant_context(acme.id):
        with tenant_context(globex.id):
            assert get_current_tenant_id() == globex.id
        assert get_current_tenant_id() == acme.id


def test_same_code_can_exist_in_two_tenants(acme, globex):
    for tenant in (acme, globex):
        with tenant_context(tenant.id):
            Person.objects.create(employee_code="EMP-1", first_name="Same")
    with tenant_context(acme.id):
        assert Person.objects.count() == 1


def test_every_tenant_table_has_row_level_security():
    """Fails the build when someone adds a TenantModel but forgets enable_tenant_rls()."""
    tables = [
        model._meta.db_table
        for model in apps.get_models()
        if issubclass(model, TenantModel) and not model._meta.abstract
    ]
    assert tables, "no tenant tables found"
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relname FROM pg_class WHERE relname = ANY(%s) AND relrowsecurity AND relforcerowsecurity",
            [tables],
        )
        protected = {row[0] for row in cursor.fetchall()}
    assert set(tables) - protected == set()


def test_database_role_cannot_bypass_row_level_security():
    with connection.cursor() as cursor:
        cursor.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
        assert cursor.fetchone()[0] is False


@pytest.mark.django_db(transaction=True)
def test_set_current_tenant_needs_a_transaction(acme):
    with pytest.raises(RuntimeError, match="open transaction"):
        set_current_tenant(acme.id)


@pytest.mark.django_db(transaction=True)
def test_tenant_does_not_leak_after_a_request(acme):
    """The setting is transaction-local: the next user of this connection starts with none."""
    from .conftest import logged_in_client, make_user

    make_user(acme)
    logged_in_client(acme)
    assert get_current_tenant_id() is None


def test_org_fixture_builds_inside_a_tenant(acme):
    plant, dept, designation = make_org(acme)
    assert plant.tenant_id == acme.id and dept.plant_id == plant.id and designation.name
