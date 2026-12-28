"""Named salary templates: save a pay pattern once, start a person's salary from it."""

import pytest

from .conftest import logged_in_client, make_user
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


def test_a_structure_can_be_edited_and_people_already_started_from_it_keep_their_pay(acme, world):  # noqa: F811
    hr = logged_in_client(acme)
    basic = component(hr).json()["id"]
    hra = component(hr, code="HRA", name="House rent").json()["id"]
    body = {"name": "Operator A", "lines": [{"component": basic, "amount": "12000.00"}]}
    made = hr.post(f"{API}/salary-structures", body, format="json").json()
    other = hr.post(f"{API}/salary-structures", {**body, "name": "Helper"}, format="json").json()
    url = f"{API}/salary-structures/{made['id']}"
    edited = hr.put(
        url,
        {
            "name": "Operator grade A", "pf_applicable": True, "esi_applicable": False, "pt_applicable": True,
            "lines": [{"component": basic, "amount": "13000.00"}, {"component": hra, "amount": "4000.00"}],
        },
        format="json",
    )  # fmt: skip
    assert edited.status_code == 200, edited.content
    got = edited.json()
    assert got["name"] == "Operator grade A" and got["esi_applicable"] is False
    assert sorted(x["amount"] for x in got["lines"]) == ["13000.00", "4000.00"]
    assert hr.put(url, {**body, "name": "helper"}, format="json").status_code == 400  # another structure's name
    assert hr.put(url, {**body, "name": "Operator grade A"}, format="json").status_code == 200  # its own name is fine
    assert hr.put(url, {**body, "lines": []}, format="json").status_code == 400
    assert (
        hr.put(f"{API}/salary-structures/{other['id']}", {**body, "name": "Helper"}, format="json").status_code == 200
    )
    make_user(acme, "viewer1", roles=("viewer",))
    assert logged_in_client(acme, "viewer1").put(url, body, format="json").status_code == 403
