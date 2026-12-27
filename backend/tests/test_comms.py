"""Helpdesk tickets raised by employees and handled by HR, and announcements."""

from datetime import date, timedelta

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
    for name, person in (("asha", asha), ("ravi", ravi)):
        user = make_user(acme, name, roles=())
        hr.put(f"{API}/people/{person.id}/login", {"user": str(user.id)}, format="json")
    local = make_user(acme, "local")
    hr.put(f"{API}/users/{local.id}/plants", {"plants": [str(plant.id)]}, format="json")
    return {
        "hr": hr, "local": logged_in_client(acme, "local"), "asha": logged_in_client(acme, "asha"),
        "ravi": logged_in_client(acme, "ravi"), "plant": plant, "other": other,
    }  # fmt: skip


def raise_ticket(client, **over):
    return client.post(
        f"{API}/me/tickets",
        {"category": "Payroll", "subject": "Wrong PF", "body": "PF looks off", **over},
        format="json",
    )


def test_an_employee_raises_and_follows_their_own_tickets(acme, world):
    asha, ravi = world["asha"], world["ravi"]
    made = raise_ticket(asha)
    assert made.status_code == 201 and made.json()["status"] == "open"
    assert raise_ticket(asha, subject="").status_code == 400
    mine = asha.get(f"{API}/me/tickets").json()
    assert [t["subject"] for t in mine] == ["Wrong PF"]
    assert ravi.get(f"{API}/me/tickets").json() == []
    assert ravi.get(f"{API}/me/tickets/{made.json()['id']}").status_code == 404
    reply = asha.post(f"{API}/me/tickets/{made.json()['id']}/notes", {"body": "Any update?"}, format="json")
    assert reply.status_code == 201
    assert len(asha.get(f"{API}/me/tickets/{made.json()['id']}").json()["notes"]) == 1


def test_hr_handles_a_ticket_and_internal_notes_stay_internal(acme, world):
    hr, asha = world["hr"], world["asha"]
    tid = raise_ticket(asha).json()["id"]
    assert [t["subject"] for t in hr.get(f"{API}/tickets?status=open").json()] == ["Wrong PF"]
    assert (
        hr.post(f"{API}/tickets/{tid}/notes", {"body": "Check slip 3", "internal": True}, format="json").status_code
        == 201
    )
    assert hr.post(f"{API}/tickets/{tid}/notes", {"body": "Fixed in next run"}, format="json").status_code == 201
    done = hr.patch(f"{API}/tickets/{tid}", {"status": "resolved", "priority": "high"}, format="json").json()
    assert done["status"] == "resolved" and done["resolved_at"] is not None and done["priority"] == "high"
    seen = asha.get(f"{API}/me/tickets/{tid}").json()
    assert [n["body"] for n in seen["notes"]] == ["Fixed in next run"]
    assert len(hr.get(f"{API}/tickets/{tid}").json()["notes"]) == 2
    assert hr.patch(f"{API}/tickets/{tid}", {"status": "bogus"}, format="json").status_code == 400
    assert asha.get(f"{API}/tickets").status_code == 403


def test_a_plant_limited_login_only_sees_its_own_peoples_tickets(acme, world):
    raise_ticket(world["asha"])
    raise_ticket(world["ravi"], subject="Other plant")
    assert [t["subject"] for t in world["local"].get(f"{API}/tickets").json()] == ["Wrong PF"]


def test_announcements_are_posted_by_hr_and_read_by_everyone_while_current(acme, world):
    hr, asha, ravi = world["hr"], world["asha"], world["ravi"]
    today = date.today()
    assert (
        hr.post(
            f"{API}/announcements", {"title": "Diwali holiday", "body": "Plant closed 1 Nov"}, format="json"
        ).status_code
        == 201
    )
    hr.post(
        f"{API}/announcements", {"title": "Old", "body": "x", "ends_on": str(today - timedelta(days=1))}, format="json"
    )
    hr.post(
        f"{API}/announcements",
        {"title": "Future", "body": "x", "starts_on": str(today + timedelta(days=5))},
        format="json",
    )
    hr.post(
        f"{API}/announcements", {"title": "Plant 2 only", "body": "x", "plant": str(world["other"].id)}, format="json"
    )
    assert [a["title"] for a in asha.get(f"{API}/announcements").json()] == ["Diwali holiday"]
    assert sorted(a["title"] for a in ravi.get(f"{API}/announcements").json()) == ["Diwali holiday", "Plant 2 only"]
    assert asha.post(f"{API}/announcements", {"title": "x", "body": "y"}, format="json").status_code == 403
    first = hr.get(f"{API}/announcements?all=1").json()
    assert len(first) == 4
    assert hr.delete(f"{API}/announcements/{first[0]['id']}").status_code == 204
