import json

import pytest

from apps.core.models import AuditLog
from apps.people.models import Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_employee_record import viewer_client

pytestmark = pytest.mark.django_db


@pytest.fixture
def person(acme):
    with tenant_context(acme.id):
        return Person.objects.create(employee_code="E-1", first_name="Asha", last_name="Rao")


@pytest.fixture
def admin(acme, person):
    make_user(acme)
    return logged_in_client(acme)


def url(person):
    return f"/api/v1/people/{person.id}"


def test_basic_details_can_be_edited(admin, person):
    response = admin.patch(
        url(person),
        {"first_name": "Asha K", "date_of_birth": "1990-05-17", "gender": "female", "joined_on": "2024-01-01"},
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["first_name"] == "Asha K" and body["date_of_birth"] == "1990-05-17"
    assert body["full_name"] == "Asha K Rao"


def test_a_change_is_audited_by_field_name_without_personal_values(acme, admin, person):
    admin.patch(url(person), {"first_name": "Asha K", "date_of_birth": "1990-05-17"}, format="json")
    with tenant_context(acme.id):
        rows = list(AuditLog.objects.filter(action="people.person.update"))
    assert len(rows) == 1
    assert rows[0].changes == {"fields": ["date_of_birth", "first_name"]}
    assert "1990" not in json.dumps(rows[0].changes)


def test_saving_without_changes_leaves_no_audit_entry(acme, admin, person):
    admin.patch(url(person), {"first_name": "Asha"}, format="json")
    with tenant_context(acme.id):
        assert not AuditLog.objects.filter(action="people.person.update").exists()


def test_status_cannot_be_changed_here(admin, person):
    admin.patch(url(person), {"status": "exited"}, format="json")
    assert admin.get(url(person)).json()["status"] == "active"


def test_employee_code_must_stay_unique_but_may_be_kept(acme, admin, person):
    with tenant_context(acme.id):
        Person.objects.create(employee_code="E-2", first_name="Kiran")
    assert admin.patch(url(person), {"employee_code": "E-2"}, format="json").status_code == 400
    assert admin.patch(url(person), {"employee_code": "E-1", "first_name": "Asha"}, format="json").status_code == 200
    assert admin.patch(url(person), {"employee_code": "E-7"}, format="json").status_code == 200


def test_a_first_name_cannot_be_blanked(admin, person):
    assert admin.patch(url(person), {"first_name": "  "}, format="json").status_code == 400


def test_a_full_replace_is_refused(admin, person):
    assert admin.put(url(person), {"employee_code": "E-1", "first_name": "X"}, format="json").status_code == 403


def test_viewers_cannot_edit(acme, person):
    assert viewer_client(acme).patch(url(person), {"first_name": "Hacked"}, format="json").status_code == 403


def test_another_company_cannot_edit(globex, person):
    make_user(globex, "hr")
    assert logged_in_client(globex).patch(url(person), {"first_name": "Hacked"}, format="json").status_code == 404


def test_dates_can_be_cleared_with_null(admin, person):
    admin.patch(url(person), {"date_of_birth": "1990-05-17"}, format="json")
    response = admin.patch(url(person), {"date_of_birth": None, "joined_on": None, "gender": ""}, format="json")
    assert response.status_code == 200 and response.json()["date_of_birth"] is None


def test_probation_and_reporting_line_are_kept_and_counted(acme, admin, person):
    with tenant_context(acme.id):
        boss = Person.objects.create(employee_code="E-2", first_name="Meera")
    body = admin.patch(url(person), {"probation_ends": "2025-07-01", "reports_to": str(boss.id)}, format="json").json()
    assert body["probation_ends"] == "2025-07-01" and body["reports_to"] == {"id": str(boss.id), "name": "Meera"}
    assert admin.get(url(boss)).json()["direct_reports"] == 1
    assert admin.patch(url(boss), {"reports_to": str(boss.id)}, format="json").status_code == 400  # not their own boss
    assert admin.patch(url(person), {"reports_to": None}, format="json").json()["reports_to"] is None


def test_personal_details_addresses_and_background_are_saved(admin, person):
    body = admin.patch(
        url(person),
        {
            "middle_name": "K", "display_name": "Asha R", "work_email": "asha@acme.test", "work_phone": "9000000001",
            "marital_status": "married", "nationality": "Indian", "mother_tongue": "Telugu", "home_state": "Telangana",
            "tshirt_size": "M", "personal_email": "asha@home.test", "current_address": "12 Main Road",
            "permanent_address": "Village Road", "previous_job_title": "Technician", "interests": "Cricket",
            "professional_summary": "Ten years in machining.",
        },
        format="json",
    ).json()  # fmt: skip
    assert body["display_name"] == "Asha R" and body["current_address"] == "12 Main Road"
    assert body["full_name"] == "Asha K Rao"
    assert admin.patch(url(person), {"work_email": "not-an-email"}, format="json").status_code == 400
