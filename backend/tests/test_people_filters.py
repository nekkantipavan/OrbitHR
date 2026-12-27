"""The People list can be narrowed by plant, department, status and probation."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.people.models import Person
from common.tenancy import tenant_context

from .test_self_service import API, world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_filters(acme, world):  # noqa: F811
    hr, asha = world["hr"], world["asha"]
    with tenant_context(acme.id):
        Person.objects.filter(pk=asha.pk).update(probation_ends=timezone.localdate() + timedelta(30))
        Person.objects.create(employee_code="E9", first_name="Nojob")
    job = hr.get(f"{API}/people/{asha.id}").json()["current_job"]
    assert job["department"]
    plant = hr.get(f"{API}/plants").json()[0]["id"]
    unit = next(u for u in hr.get(f"{API}/org-units").json() if u["name"] == job["department"])["id"]

    def codes(query):
        r = hr.get(f"{API}/people?{query}")
        assert r.status_code == 200, r.content
        return [p["employee_code"] for p in r.json()["results"]]

    assert codes(f"plant={plant}") == ["E1", "E2"]
    assert codes(f"department={unit}") == ["E1", "E2"]
    assert codes("probation=1") == ["E1"]
    assert codes("status=exited") == []
    assert hr.get(f"{API}/people?plant=nonsense").status_code == 400
