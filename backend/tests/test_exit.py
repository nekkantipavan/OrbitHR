"""Ending someone's employment, and what is left to settle with them."""

from datetime import date

import pytest

from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_payroll_api import API, component, set_salary, world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_exit_closes_the_job_the_day_after_the_last_working_day(acme, world):  # noqa: F811
    hr, person = logged_in_client(acme), world["person"]
    url = f"{API}/people/{person.id}/exit"
    assert hr.post(url, {"last_working_day": "2023-01-01"}, format="json").status_code == 400  # before they joined
    done = hr.post(url, {"last_working_day": "2025-01-15"}, format="json")
    assert done.status_code == 200 and done.json()["status"] == "exited"
    with tenant_context(acme.id):
        assert Employment.objects.get(person=person).valid_to == date(2025, 1, 16)
        assert Person.objects.get(pk=person.pk).exited_on == date(2025, 1, 15)
    assert hr.post(url, {"last_working_day": "2025-02-01"}, format="json").status_code == 400  # already left


def test_a_future_last_day_is_notice_and_permission_is_needed(acme, world):  # noqa: F811
    url = f"{API}/people/{world['person'].id}/exit"
    make_user(acme, "view", roles=("viewer",))
    body = {"last_working_day": "2099-01-31"}
    assert logged_in_client(acme, "view").post(url, body, format="json").status_code == 403
    assert logged_in_client(acme).post(url, body, format="json").json()["status"] == "notice"


def test_settlement_lists_gratuity_loans_and_leave_left(acme, world):  # noqa: F811
    hr, person = logged_in_client(acme), world["person"]
    set_salary(hr, person, component(hr).json()["id"], valid_from="2024-01-01")
    hr.post(
        f"{API}/people/{person.id}/loans",
        {"amount": "5000", "instalment": "1000", "starts_on": "2025-01-01"},
        format="json",
    )
    hr.post(f"{API}/leave-types", {"code": "EL", "name": "Earned", "annual_days": 12}, format="json")
    with tenant_context(acme.id):
        Person.objects.filter(pk=person.pk).update(joined_on=date(2019, 1, 1))
    url = f"{API}/people/{person.id}/settlement?on=2025-01-31"
    first = hr.get(url).json()
    assert first["gratuity"] is None  # no rule entered
    rules = {"days_per_year": 15, "month_days": 26, "min_years": 5, "cap": 2000000}
    body = {"kind": "gratuity", "effective_from": "2020-01-01", "rules": rules}
    assert hr.post(f"{API}/statutory-rules", body, format="json").status_code == 201
    data = hr.get(url).json()
    assert data["gratuity"] == {"years": 6, "eligible": True, "amount": "41538.00"}
    assert data["loans_outstanding"] == "5000.00"
    assert data["leave_left"] == [{"code": "EL", "name": "Earned", "days": "12.0"}]
