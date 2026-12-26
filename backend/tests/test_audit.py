import pytest
from django.db import DatabaseError, connection, transaction

from apps.core.models import AuditLog
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db


def create_person(client, code="E-1"):
    return client.post("/api/v1/people", {"employee_code": code, "first_name": "Asha"}, format="json").json()


def test_creating_a_person_is_recorded_with_who_did_it(acme):
    user = make_user(acme)
    client = logged_in_client(acme)
    person = create_person(client)
    with tenant_context(acme.id):
        entry = AuditLog.objects.get(action="people.person.create")
    assert str(entry.actor_id) == str(user.id)
    assert str(entry.object_id) == person["id"]
    assert entry.object_type == "people.person"
    assert entry.changes["employee_code"] == "E-1"


def test_a_job_change_is_recorded(acme):
    plant, dept, designation = make_org(acme)
    make_user(acme)
    client = logged_in_client(acme)
    person = create_person(client)
    response = client.post(
        f"/api/v1/people/{person['id']}/employment",
        {"effective_from": "2025-04-01", "designation": str(designation.id), "plant": str(plant.id)},
        format="json",
    )
    assert response.status_code == 201
    with tenant_context(acme.id):
        entry = AuditLog.objects.get(action="people.employment.change")
    assert str(entry.object_id) == person["id"]
    assert entry.changes["effective_from"] == "2025-04-01"


def test_a_failed_change_leaves_no_audit_entry(acme):
    make_user(acme)
    client = logged_in_client(acme)
    client.post("/api/v1/people", {"employee_code": "E-1"}, format="json")  # missing first name
    with tenant_context(acme.id):
        assert not AuditLog.objects.filter(action="people.person.create").exists()


def test_granting_a_role_is_recorded(acme):
    from apps.accounts import services as access

    user = make_user(acme, "someone", roles=())
    admin = make_user(acme, "boss")
    with tenant_context(acme.id):
        access.grant_role(user, "viewer", actor=admin)
        entry = AuditLog.objects.get(action="access.role.grant", changes__role="viewer")
    assert str(entry.actor_id) == str(admin.id)
    assert entry.changes == {"user": "someone", "role": "viewer"}


def test_audit_log_endpoint_lists_newest_first_and_filters(acme):
    make_user(acme)
    client = logged_in_client(acme)
    first = create_person(client, "E-1")
    create_person(client, "E-2")
    rows = client.get("/api/v1/audit-log").json()["results"]
    assert [r["changes"]["employee_code"] for r in rows if r["action"] == "people.person.create"] == ["E-2", "E-1"]
    only = client.get("/api/v1/audit-log", {"object_id": first["id"]}).json()["results"]
    assert {r["object_id"] for r in only} == {first["id"]}


def test_only_people_with_audit_view_can_read_the_log(acme):
    make_user(acme, roles=("viewer",))
    assert logged_in_client(acme).get("/api/v1/audit-log").status_code == 403


def test_one_company_never_sees_anothers_audit_entries(acme, globex):
    make_user(acme)
    make_user(globex, "hr")
    create_person(logged_in_client(globex))
    actions = [r["action"] for r in logged_in_client(acme).get("/api/v1/audit-log").json()["results"]]
    assert "people.person.create" not in actions  # that happened in the other company


def test_the_database_refuses_to_edit_or_delete_audit_entries(acme):
    make_user(acme)
    create_person(logged_in_client(acme))
    with tenant_context(acme.id):
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("UPDATE core_auditlog SET action = 'tampered'")
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("DELETE FROM core_auditlog")
