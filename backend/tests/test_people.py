from datetime import date

import pytest
from django.db import IntegrityError, transaction

from apps.people import services
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def staffed(acme):
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        person = Person.objects.create(employee_code="EMP-1", first_name="Asha", last_name="Rao")
        job = Employment.objects.create(
            person=person, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1)
        )
    return acme, person, job, (plant, dept, designation)


def test_overlapping_job_periods_are_rejected_by_the_database(staffed):
    tenant, person, _job, (plant, _dept, designation) = staffed
    with tenant_context(tenant.id):
        with pytest.raises(IntegrityError), transaction.atomic():
            Employment.objects.create(person=person, designation=designation, plant=plant, valid_from=date(2025, 1, 1))


def test_period_must_end_after_it_starts(staffed):
    tenant, person, job, (plant, _dept, designation) = staffed
    with tenant_context(tenant.id):
        with pytest.raises(IntegrityError), transaction.atomic():
            Employment.objects.filter(pk=job.pk).update(valid_to=date(2023, 1, 1))


def test_change_employment_closes_the_old_period_and_opens_a_new_one(staffed):
    tenant, person, job, (plant, dept, _designation) = staffed
    with tenant_context(tenant.id):
        from apps.org.models import Designation

        lead = Designation.objects.create(name="Shift In-charge")
        new = services.change_employment(
            person, effective_from=date(2025, 4, 1), designation=lead, plant=plant, org_unit=dept
        )
        job.refresh_from_db()
        assert job.valid_to == date(2025, 4, 1)
        assert new.valid_to is None and new.designation == lead
        assert Employment.objects.filter(person=person).count() == 2


def test_change_employment_refuses_to_backdate_into_history(staffed):
    tenant, person, _job, (plant, _dept, designation) = staffed
    with tenant_context(tenant.id):
        with pytest.raises(services.EmploymentError):
            services.change_employment(person, effective_from=date(2024, 1, 1), designation=designation, plant=plant)


def test_people_api_lists_only_my_company_with_current_job(acme, globex):
    make_user(acme)
    make_org(acme)
    with tenant_context(acme.id):
        Person.objects.create(employee_code="A-1", first_name="Asha")
    with tenant_context(globex.id):
        Person.objects.create(employee_code="G-1", first_name="Gopal")

    client = logged_in_client(acme)
    codes = [p["employee_code"] for p in client.get("/api/v1/people").json()["results"]]
    assert codes == ["A-1"]


def test_people_api_needs_login(acme):
    from rest_framework.test import APIClient

    assert APIClient().get("/api/v1/people").status_code == 403


def test_people_api_search_and_create(acme):
    make_user(acme)
    client = logged_in_client(acme)
    created = client.post(
        "/api/v1/people", {"employee_code": "EMP-9", "first_name": "Kiran", "last_name": "Das"}, format="json"
    )
    assert created.status_code == 201
    assert created.json()["status"] == "active"
    found = client.get("/api/v1/people", {"search": "kir"}).json()["results"]
    assert [p["employee_code"] for p in found] == ["EMP-9"]
    assert client.get("/api/v1/people", {"search": "zzz"}).json()["results"] == []


def test_people_api_rejects_a_duplicate_employee_code(acme):
    make_user(acme)
    client = logged_in_client(acme)
    body = {"employee_code": "EMP-9", "first_name": "Kiran"}
    assert client.post("/api/v1/people", body, format="json").status_code == 201
    assert client.post("/api/v1/people", body, format="json").status_code == 400


def test_change_employment_endpoint(staffed):
    tenant, person, _job, (plant, dept, _designation) = staffed
    make_user(tenant)
    with tenant_context(tenant.id):
        from apps.org.models import Designation

        lead = Designation.objects.create(name="Shift In-charge")
        from apps.shifts.models import Shift

        ms = Shift.objects.create(code="MS", name="Moon shift")
    client = logged_in_client(tenant)
    response = client.post(
        f"/api/v1/people/{person.id}/employment",
        {"effective_from": "2025-04-01", "designation": str(lead.id), "plant": str(plant.id), "shift": str(ms.id)},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["current_job"]["designation"] == "Shift In-charge"
    assert response.json()["current_job"]["shift"]["code"] == "MS"
    again = client.post(
        f"/api/v1/people/{person.id}/employment",
        {"effective_from": "2025-04-01", "designation": str(lead.id), "plant": str(plant.id)},
        format="json",
    )
    assert again.status_code == 400


def test_another_company_cannot_touch_my_employee(staffed, globex):
    _tenant, person, _job, _org = staffed
    make_user(globex)
    client = logged_in_client(globex)
    assert client.get(f"/api/v1/people/{person.id}").status_code == 404
