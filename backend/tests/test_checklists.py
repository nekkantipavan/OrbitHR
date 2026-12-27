"""Onboarding and offboarding checklists: tasks per person, started from templates the company edits."""

from datetime import date

import pytest

from apps.org.models import Plant
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"


@pytest.fixture
def world(acme):
    make_user(acme)
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        other = Plant.objects.create(legal_entity=plant.legal_entity, code="P2", name="Other")
        asha = Person.objects.create(employee_code="E1", first_name="Asha")
        ravi = Person.objects.create(employee_code="E2", first_name="Ravi")
        Employment.objects.create(person=asha, designation=designation, plant=plant, valid_from=date(2024, 1, 1))
        Employment.objects.create(person=ravi, designation=designation, plant=other, valid_from=date(2024, 1, 1))
    hr = logged_in_client(acme)
    local = make_user(acme, "local")
    hr.put(f"{API}/users/{local.id}/plants", {"plants": [str(plant.id)]}, format="json")
    return {"hr": hr, "local": logged_in_client(acme, "local"), "asha": asha, "ravi": ravi}


def test_starting_a_checklist_copies_the_templates_once(acme, world):
    hr, asha = world["hr"], world["asha"]
    hr.post(f"{API}/checklist-templates", {"kind": "onboarding", "title": "Collect documents"}, format="json")
    hr.post(f"{API}/checklist-templates", {"kind": "onboarding", "title": "Issue laptop"}, format="json")
    hr.post(f"{API}/checklist-templates", {"kind": "offboarding", "title": "Return laptop"}, format="json")
    started = hr.post(f"{API}/people/{asha.id}/checklist", {"kind": "onboarding"}, format="json")
    assert started.status_code == 201
    assert [t["title"] for t in started.json()["tasks"]] == ["Collect documents", "Issue laptop"]
    again = hr.post(f"{API}/people/{asha.id}/checklist", {"kind": "onboarding"}, format="json")
    assert len(again.json()["tasks"]) == 2  # not copied twice
    assert hr.get(f"{API}/people/{asha.id}/checklist?kind=offboarding").json()["tasks"] == []


def test_a_company_with_no_templates_gets_sensible_starting_ones(acme, world):
    out = world["hr"].post(f"{API}/people/{world['asha'].id}/checklist", {"kind": "offboarding"}, format="json").json()
    titles = [t["title"] for t in out["tasks"]]
    assert "Return equipment" in titles and len(titles) >= 3
    assert world["hr"].get(f"{API}/checklist-templates?kind=offboarding").json()  # now editable data


def test_tasks_are_ticked_and_unticked_and_progress_shows_on_the_desk(acme, world):
    hr, asha = world["hr"], world["asha"]
    tasks = hr.post(f"{API}/people/{asha.id}/checklist", {"kind": "onboarding"}, format="json").json()["tasks"]
    done = hr.post(f"{API}/checklist-tasks/{tasks[0]['id']}/toggle", {}, format="json").json()
    assert done["done_on"] is not None
    desk = hr.get(f"{API}/checklists?kind=onboarding").json()
    assert desk[0]["person"]["employee_code"] == "E1" and desk[0]["done"] == 1 and desk[0]["total"] == len(tasks)
    undone = hr.post(f"{API}/checklist-tasks/{tasks[0]['id']}/toggle", {}, format="json").json()
    assert undone["done_on"] is None


def test_templates_can_be_removed_and_plant_limits_apply(acme, world):
    hr, local, asha, ravi = world["hr"], world["local"], world["asha"], world["ravi"]
    t = hr.post(f"{API}/checklist-templates", {"kind": "onboarding", "title": "Photo"}, format="json").json()
    assert hr.delete(f"{API}/checklist-templates/{t['id']}").status_code == 204
    hr.post(f"{API}/people/{ravi.id}/checklist", {"kind": "onboarding"}, format="json")
    hr.post(f"{API}/people/{asha.id}/checklist", {"kind": "onboarding"}, format="json")
    assert [d["person"]["employee_code"] for d in local.get(f"{API}/checklists?kind=onboarding").json()] == ["E1"]
    assert local.post(f"{API}/people/{ravi.id}/checklist", {"kind": "onboarding"}, format="json").status_code == 404
    assert local.get(f"{API}/people/{ravi.id}/checklist?kind=onboarding").status_code == 404
