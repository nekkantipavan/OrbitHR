"""'My updates': what happened to the signed-in employee's own requests, tickets, payslips and notices."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.comms.models import Announcement, Ticket, TicketNote
from apps.expenses.models import ExpenseClaim
from apps.leave.models import LeaveRequest, LeaveType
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
        asha = Person.objects.create(employee_code="E1", first_name="Asha")
        ravi = Person.objects.create(employee_code="E2", first_name="Ravi")
        for p in (asha, ravi):
            Employment.objects.create(person=p, designation=designation, plant=plant, valid_from=date(2024, 1, 1))
        lt = LeaveType.objects.create(code="CL", name="Casual", annual_days=12)
    hr = logged_in_client(acme)
    for name, person in (("asha", asha), ("ravi", ravi)):
        user = make_user(acme, name, roles=())
        hr.put(f"{API}/people/{person.id}/login", {"user": str(user.id)}, format="json")
    return {
        "asha": asha,
        "ravi": ravi,
        "lt": lt,
        "a": logged_in_client(acme, "asha"),
        "r": logged_in_client(acme, "ravi"),
    }


def kinds(client):
    return [u["kind"] for u in client.get(f"{API}/me/updates").json()["items"]]


def test_a_decided_request_shows_up_for_its_owner_only(acme, world):
    now = timezone.now()
    with tenant_context(acme.id):
        LeaveRequest.objects.create(
            person=world["asha"], leave_type=world["lt"], start_date=date(2025, 1, 6), end_date=date(2025, 1, 6),
            days=Decimal("1"), status="approved", requested_by_id=world["asha"].id, decided_at=now,
        )  # fmt: skip
        LeaveRequest.objects.create(
            person=world["asha"], leave_type=world["lt"], start_date=date(2025, 2, 6), end_date=date(2025, 2, 6),
            days=Decimal("1"), status="pending", requested_by_id=world["asha"].id,
        )  # fmt: skip
        ExpenseClaim.objects.create(
            person=world["asha"], spent_on=date(2025, 1, 2), category="Travel", amount=Decimal("100"),
            status="rejected", requested_by_id=world["asha"].id, decided_at=now,
        )  # fmt: skip
    data = world["a"].get(f"{API}/me/updates").json()
    assert sorted(kinds(world["a"])) == ["expense", "leave"]
    assert "approved" in data["items"][0]["text"] or "rejected" in data["items"][0]["text"]
    assert kinds(world["r"]) == []


def test_old_decisions_drop_off_and_notices_and_ticket_answers_appear(acme, world):
    old = timezone.now() - timedelta(days=60)
    with tenant_context(acme.id):
        LeaveRequest.objects.create(
            person=world["asha"], leave_type=world["lt"], start_date=date(2025, 1, 6), end_date=date(2025, 1, 6),
            days=Decimal("1"), status="approved", requested_by_id=world["asha"].id, decided_at=old,
        )  # fmt: skip
        Announcement.objects.create(title="Diwali holiday", body="Closed", created_by_id=world["asha"].id)
        t = Ticket.objects.create(person=world["asha"], category="Payroll", subject="Wrong PF", body="x")
        TicketNote.objects.create(
            ticket=t, author_id=world["ravi"].id, author_name="hr", body="Internal", internal=True
        )
        TicketNote.objects.create(ticket=t, author_id=world["ravi"].id, author_name="hr", body="Fixed")
    assert sorted(kinds(world["a"])) == ["notice", "ticket"]
    items = world["a"].get(f"{API}/me/updates").json()["items"]
    assert [i["link"] for i in items if i["kind"] == "ticket"] == ["/help"]


def test_unread_count_follows_the_last_seen_time(acme, world):
    with tenant_context(acme.id):
        Announcement.objects.create(title="A", body="x", created_by_id=world["asha"].id)
    assert world["a"].get(f"{API}/me/updates").json()["unread"] == 1
    assert world["a"].post(f"{API}/me/updates/seen").status_code == 204
    assert world["a"].get(f"{API}/me/updates").json()["unread"] == 0
    assert world["r"].get(f"{API}/me/updates").json()["unread"] == 1


def test_an_unlinked_login_gets_404(acme, world):
    make_user(acme, "loner", roles=())
    assert logged_in_client(acme, "loner").get(f"{API}/me/updates").status_code == 404
