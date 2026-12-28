"""Named salary templates: save a pay pattern once, start a person's salary from it."""

import pytest

from .conftest import logged_in_client
from .test_payroll_api import API, component, world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_a_structure_is_saved_listed_and_removed(acme, world):  # noqa: F811
    hr, boss = logged_in_client(acme), logged_in_client(acme, "boss")
    basic = component(hr).json()["id"]
    body = {
        "name": "Operator grade A",
        "pf_applicable": True, "esi_applicable": False, "pt_applicable": True,
        "lines": [{"component": basic, "amount": "12000.00"}],
    }  # fmt: skip
    made = hr.post(f"{API}/salary-structures", body, format="json")
    assert made.status_code == 201
    listed = hr.get(f"{API}/salary-structures").json()
    assert [
        (s["name"], s["esi_applicable"], s["lines"][0]["amount"], s["lines"][0]["component"]["id"]) for s in listed
    ] == [("Operator grade A", False, "12000.00", basic)]
    assert hr.post(f"{API}/salary-structures", body, format="json").status_code == 400  # same name
    assert hr.post(f"{API}/salary-structures", {**body, "name": "Empty", "lines": []}, format="json").status_code == 400
    assert hr.delete(f"{API}/salary-structures/{made.json()['id']}").status_code == 204
    assert hr.get(f"{API}/salary-structures").json() == []
    assert boss.get(f"{API}/salary-structures").status_code in (200, 403)
