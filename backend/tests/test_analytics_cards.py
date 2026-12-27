"""The extra figures behind the dashboard cards and charts."""

from datetime import date

import pytest

from apps.org.models import Plant
from apps.people.models import Person
from apps.talent.models import Opening
from common.tenancy import tenant_context

from .test_self_service import API, world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_gender_tenure_monthly_movement_and_openings(acme, world):  # noqa: F811
    hr, asha, ravi = world["hr"], world["asha"], world["ravi"]
    with tenant_context(acme.id):
        Person.objects.filter(pk=asha.pk).update(gender="female", joined_on=date(2025, 1, 10))
        Person.objects.filter(pk=ravi.pk).update(joined_on=date(2020, 1, 1))
        Opening.objects.create(plant=Plant.objects.first(), title="Fitter", positions=3)
        Opening.objects.create(plant=Plant.objects.first(), title="Old", positions=1, status="closed")
    d = hr.get(f"{API}/analytics?on=2025-01-31").json()
    assert d["by_gender"] == [{"name": "Not recorded", "count": 1}, {"name": "female", "count": 1}]
    assert d["by_tenure"] == [{"name": "Under 1 year", "count": 1}, {"name": "5 years or more", "count": 1}]
    assert len(d["monthly"]) == 6
    assert d["monthly"][-1] == {"month": "2025-01", "joined": 1, "left": 0}
    assert d["open_positions"] == 3
