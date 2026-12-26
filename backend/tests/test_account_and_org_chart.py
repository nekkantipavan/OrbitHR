"""Changing your own password, and the org chart by department."""

from datetime import date

import pytest

from apps.core.models import AuditLog
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import PASSWORD, logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"
NEW = "Plant-Floor-2026!"


def test_changing_your_own_password_needs_the_current_one_and_keeps_you_signed_in(acme):
    make_user(acme)
    client = logged_in_client(acme)
    url = f"{API}/auth/password"
    assert client.post(url, {"current_password": "wrong", "new_password": NEW}, format="json").status_code == 400
    assert client.post(url, {"current_password": PASSWORD, "new_password": "short"}, format="json").status_code == 400
    assert client.post(url, {"current_password": PASSWORD, "new_password": NEW}, format="json").status_code == 204
    assert client.get(f"{API}/auth/me").status_code == 200
    assert logged_in_client(acme, "hr", NEW)
    with tenant_context(acme.id):
        entry = AuditLog.objects.get(action="access.password.change")
        assert NEW not in str(entry.changes)


def test_the_org_chart_groups_people_by_department(acme):
    make_user(acme)
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        for code, unit in (("E1", dept), ("E2", None)):
            person = Person.objects.create(employee_code=code, first_name=code)
            Employment.objects.create(
                person=person, designation=designation, plant=plant, org_unit=unit, valid_from=date(2024, 1, 1)
            )
    data = logged_in_client(acme).get(f"{API}/org-chart?plant={plant.id}").json()
    assert data["total"] == 2
    assert [(u["name"], [p["employee_code"] for p in u["people"]]) for u in data["units"]] == [("Production", ["E1"])]
    assert [p["employee_code"] for p in data["unassigned"]] == ["E2"]
    make_user(acme, "nobody", roles=())
    assert logged_in_client(acme, "nobody").get(f"{API}/org-chart?plant={plant.id}").status_code == 403
