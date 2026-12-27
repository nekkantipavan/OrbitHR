"""A user limited to some plants sees and changes only those plants' people, attendance, leave and pay."""

from datetime import date

import pytest

from apps.org.models import Designation, OrgUnit, Plant
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"


@pytest.fixture
def world(acme):
    make_user(acme)  # 'hr', company-wide
    local = make_user(acme, "local")
    here, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        there = Plant.objects.create(legal_entity=here.legal_entity, code="P2", name="Other Plant", state="Karnataka")
        OrgUnit.objects.create(plant=there, kind="department", code="QA", name="Quality")
        people = {}
        for code, plant in (("E1", here), ("E2", there)):
            people[code] = Person.objects.create(employee_code=code, first_name=code)
            Employment.objects.create(
                person=people[code], designation=designation, plant=plant, valid_from=date(2024, 1, 1)
            )
        people["E3"] = Person.objects.create(employee_code="E3", first_name="Unplaced")
    hr = logged_in_client(acme)
    assert hr.put(f"{API}/users/{local.id}/plants", {"plants": [str(here.id)]}, format="json").status_code == 200
    return {
        "here": here,
        "there": there,
        "designation": Designation,
        "role": designation,
        "people": people,
        "hr": hr,
        "local": logged_in_client(acme, "local"),
        "local_user": local,
    }


def codes(response):
    return [p["employee_code"] for p in response.json()["results"]]


def test_the_people_list_and_every_record_stop_at_the_plant(world):
    local, hr, people = world["local"], world["hr"], world["people"]
    assert codes(hr.get(f"{API}/people")) == ["E1", "E2", "E3"]
    assert codes(local.get(f"{API}/people")) == ["E1"]
    mine, other = people["E1"].id, people["E2"].id
    assert local.get(f"{API}/people/{mine}").status_code == 200
    for person in (other, people["E3"].id):
        for tail in (
            "",
            "/contacts",
            "/statutory",
            "/bank-accounts",
            "/documents",
            "/salary",
            "/badges",
            "/leave-balances",
            "/attendance?from=2025-01-01&to=2025-01-31",
        ):
            url = f"{API}/people/{person}{tail}"
            if hr.get(url).status_code == 200:
                assert local.get(url).status_code == 404, url
    assert local.patch(f"{API}/people/{other}", {"first_name": "X"}, format="json").status_code == 404


def test_only_company_wide_users_add_people_or_move_them_out(world):
    local, here, there = world["local"], world["here"], world["there"]
    body = {"employee_code": "E9", "first_name": "New"}
    assert local.post(f"{API}/people", body, format="json").status_code == 400  # a limited login must place the person
    move = {"effective_from": "2025-02-01", "designation": str(world["role"].id), "plant": str(there.id)}
    url = f"{API}/people/{world['people']['E1'].id}/employment"
    assert local.post(url, move, format="json").status_code == 404
    assert local.post(url, {**move, "plant": str(here.id)}, format="json").status_code == 201


def test_plants_lists_and_plant_screens(world):
    local, here, there = world["local"], world["here"], world["there"]
    assert [p["id"] for p in local.get(f"{API}/plants").json()] == [str(here.id)]
    assert "QA" not in [u["code"] for u in local.get(f"{API}/org-units").json()]
    for url in (
        "attendance?plant={}&date=2025-01-06",
        "attendance/report?plant={}&from=2025-01-01&to=2025-01-31",
        "attendance/overtime?plant={}&from=2025-01-01&to=2025-01-31",
        "roster?plant={}&week=2025-01-06",
    ):
        full = f"{API}/{url}"
        assert world["hr"].get(full.format(there.id)).status_code == 200, url
        assert local.get(full.format(here.id)).status_code == 200, url
        assert local.get(full.format(there.id)).status_code == 404, url


def test_payroll_runs_of_another_plant_are_not_there(world):
    hr, local, here, there = world["hr"], world["local"], world["here"], world["there"]
    other = hr.post(f"{API}/payroll-runs", {"year": 2025, "month": 1, "plant": str(there.id)}, format="json").json()
    assert local.get(f"{API}/payroll-runs").json() == []
    for tail in ("", "/payslips.pdf", "/bank-advice", "/return-files"):
        assert local.get(f"{API}/payroll-runs/{other['id']}{tail}").status_code == 404, tail
    assert local.post(f"{API}/payroll-runs/{other['id']}/generate", {}, format="json").status_code == 404
    assert local.post(f"{API}/payroll-runs/{other['id']}/approve").status_code == 404
    month = {"year": 2025, "month": 2}
    assert local.post(f"{API}/payroll-runs", {**month, "plant": str(there.id)}, format="json").status_code == 404
    assert local.post(f"{API}/payroll-runs", {**month, "plant": str(here.id)}, format="json").status_code == 201


def test_leave_holidays_devices_and_roster_changes(world):
    hr, local, here, there, people = (world[k] for k in ("hr", "local", "here", "there", "people"))
    kind = hr.post(
        f"{API}/leave-types", {"code": "CL", "name": "Casual", "is_paid": True, "days_per_year": 12}, format="json"
    ).json()
    ask = {"leave_type": kind["id"], "start_date": "2025-01-07", "end_date": "2025-01-07"}
    theirs = hr.post(f"{API}/leave-requests", {**ask, "person": str(people["E2"].id)}, format="json").json()
    assert local.get(f"{API}/leave-requests").json() == []
    assert local.post(f"{API}/leave-requests/{theirs['id']}/cancel").status_code == 404
    assert (
        local.post(f"{API}/leave-requests/{theirs['id']}/decide", {"decision": "approve"}, format="json").status_code
        == 404
    )
    assert (
        local.post(f"{API}/leave-requests", {**ask, "person": str(people["E2"].id)}, format="json").status_code == 404
    )

    day = {"date": "2025-01-26", "name": "Republic Day"}
    assert local.post(f"{API}/holidays", day, format="json").status_code == 403  # every plant
    assert local.post(f"{API}/holidays", {**day, "plant": str(there.id)}, format="json").status_code == 404
    assert local.post(f"{API}/holidays", {**day, "plant": str(here.id)}, format="json").status_code == 201

    gate = {"code": "g2", "name": "Gate", "plant": str(there.id)}
    assert local.post(f"{API}/devices", gate, format="json").status_code == 404
    assert hr.post(f"{API}/devices", gate, format="json").status_code == 201
    assert local.get(f"{API}/devices").json() == []

    off = {"person": str(people["E2"].id), "date": "2025-01-07", "shift": None}
    assert local.put(f"{API}/roster/overrides", off, format="json").status_code == 404


def test_company_wide_settings_and_administration_are_closed(world):
    local = world["local"]
    permissions = local.get(f"{API}/auth/me").json()["permissions"]
    assert "people.view" in permissions
    assert not {"access.manage", "audit.view", "shifts.manage"} & set(permissions)
    for url in ("users", "roles", "audit-log"):
        assert local.get(f"{API}/{url}").status_code == 403, url
    component = {"code": "BASIC", "name": "Basic", "kind": "earning"}
    assert local.post(f"{API}/pay-components", component, format="json").status_code == 403
    rule = {"kind": "ot", "effective_from": "2025-01-01", "rules": {}}
    assert local.post(f"{API}/statutory-rules", rule, format="json").status_code == 403
    assert local.post(f"{API}/leave-types", {"code": "SL", "name": "Sick"}, format="json").status_code == 403
    assert local.patch(f"{API}/attendance/policy", {"grace_minutes": 5}, format="json").status_code == 403


def test_setting_plants(world, acme, globex):
    hr, here, user = world["hr"], world["here"], world["local_user"]
    url = f"{API}/users/{user.id}/plants"
    assert hr.get(url).json() == {"plants": [str(here.id)]}
    foreign, _, _ = make_org(globex)
    assert hr.put(url, {"plants": [str(foreign.id)]}, format="json").status_code == 400
    assert world["local"].put(url, {"plants": []}, format="json").status_code == 403
    listed = {u["username"]: u["plants"] for u in hr.get(f"{API}/users").json()}
    assert listed == {"hr": [], "local": [str(here.id)]}
    me = hr.get(f"{API}/auth/me").json()
    own = next(u for u in hr.get(f"{API}/users").json() if u["username"] == me["username"])
    assert hr.put(f"{API}/users/{own['id']}/plants", {"plants": [str(here.id)]}, format="json").status_code == 400
    assert hr.put(url, {"plants": []}, format="json").status_code == 200
    assert codes(world["local"].get(f"{API}/people")) == ["E1", "E2", "E3"]


def test_a_limited_login_adds_people_to_its_own_plants_with_their_first_job(world):
    local, hr, here, there = world["local"], world["hr"], world["here"], world["there"]
    job = {"designation": str(world["role"].id), "plant": str(here.id), "effective_from": "2025-03-03"}
    made = local.post(f"{API}/people", {"employee_code": "E9", "first_name": "New", "job": job}, format="json")
    assert made.status_code == 201, made.content
    assert made.json()["current_job"]["plant"] == here.name
    assert "E9" in codes(local.get(f"{API}/people"))  # visible to the person who added them
    elsewhere = {**job, "plant": str(there.id)}
    refused = local.post(f"{API}/people", {"employee_code": "E8", "first_name": "No", "job": elsewhere}, format="json")
    assert refused.status_code == 404
    assert "E8" not in codes(hr.get(f"{API}/people"))  # nothing half-made
    # a company-wide login may still add someone with no job yet
    assert hr.post(f"{API}/people", {"employee_code": "E7", "first_name": "Later"}, format="json").status_code == 201
    # without a start date the job begins on the joining date
    joined = {
        "employee_code": "E6",
        "first_name": "Dated",
        "joined_on": "2025-04-01",
        "job": {"designation": job["designation"], "plant": job["plant"]},
    }
    assert local.post(f"{API}/people", joined, format="json").status_code == 201
