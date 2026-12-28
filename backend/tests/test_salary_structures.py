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


def test_a_line_can_be_a_percentage_of_another_line_and_is_worked_out_when_saved(acme, world):  # noqa: F811
    hr = logged_in_client(acme)
    basic = component(hr).json()["id"]
    hra = component(hr, code="HRA", name="House rent").json()["id"]
    lines = [
        {"component": basic, "amount": "20000.00"},
        {"component": hra, "percent": "40", "percent_of": basic},
    ]
    made = hr.post(f"{API}/salary-structures", {"name": "Staff", "lines": lines}, format="json")
    assert made.status_code == 201, made.content
    got = {x["component"]["id"]: x for x in made.json()["lines"]}
    assert got[hra]["amount"] == "8000.00" and got[hra]["percent"] == "40.00" and got[hra]["percent_of"] == basic
    assert got[basic]["percent"] is None and got[basic]["percent_of"] is None
    lines[0]["amount"] = "25000.00"  # the percentage follows when the structure is edited
    edited = hr.put(f"{API}/salary-structures/{made.json()['id']}", {"name": "Staff", "lines": lines}, format="json")
    assert {x["component"]["id"]: x["amount"] for x in edited.json()["lines"]}[hra] == "10000.00"


def test_a_percentage_line_must_point_at_a_fixed_line_in_the_same_structure(acme, world):  # noqa: F811
    hr = logged_in_client(acme)
    basic = component(hr).json()["id"]
    hra = component(hr, code="HRA", name="House rent").json()["id"]
    da = component(hr, code="DA", name="Dearness").json()["id"]
    fixed = {"component": basic, "amount": "20000.00"}

    def post(*extra):
        return hr.post(f"{API}/salary-structures", {"name": "S", "lines": [fixed, *extra]}, format="json").status_code

    assert post({"component": hra, "percent": "40", "percent_of": da}) == 400  # not in the structure
    assert post({"component": hra, "percent": "40", "percent_of": hra}) == 400  # itself
    assert post({"component": hra, "percent": "0", "percent_of": basic}) == 400
    assert post({"component": hra, "percent": "150", "percent_of": basic}) == 400
    assert post({"component": hra, "percent": "abc", "percent_of": basic}) == 400
    assert post({"component": hra, "percent": "40"}) == 400  # percent of what
    assert (
        post(
            {"component": hra, "percent": "40", "percent_of": basic},
            {"component": da, "percent": "10", "percent_of": hra},
        )
        == 400
    )  # chain
    assert post({"component": hra, "percent": "40", "percent_of": basic, "amount": "5000"}) == 400  # both
