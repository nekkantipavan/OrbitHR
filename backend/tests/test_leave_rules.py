"""Rules a company can put on a leave type: notice, longest request, a reason, probation."""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.leave.models import LeaveType
from common.tenancy import tenant_context

from .conftest import logged_in_client
from .test_self_service import API, world  # noqa: F401

pytestmark = pytest.mark.django_db


def monday(weeks: int) -> date:
    today = timezone.localdate()
    return today + timedelta(days=7 * weeks - today.weekday())


def ask(client, url, leave_type, start, days=1, **extra):
    body = {"leave_type": str(leave_type), "start_date": str(start), "end_date": str(start + timedelta(days - 1))}
    return client.post(url, {**body, **extra}, format="json")


def test_the_rules_of_a_leave_type_are_applied(acme, world):  # noqa: F811
    hr, asha = world["hr"], world["asha"]
    with tenant_context(acme.id):
        User.objects.filter(pk=world["staff"].pk).update(person_id=asha.id)
    me = logged_in_client(acme, "asha")
    cl = world["casual"].id
    url = f"{API}/leave-types/{cl}"
    rules = {"notice_days": 30, "max_days_per_request": "2", "reason_required": True}
    assert hr.patch(url, rules, format="json").status_code == 200
    far, near = monday(10), monday(1)
    if far.year != timezone.localdate().year or near.year != far.year:
        with tenant_context(acme.id):
            LeaveType.objects.filter(pk=cl).update(notice_days=0)

    def refused(r, word):
        assert r.status_code == 400 and word in r.content.decode(), r.content

    refused(ask(me, f"{API}/me/leave", cl, far), "reason")
    refused(ask(me, f"{API}/me/leave", cl, far, days=3, reason="x"), "at most 2")
    if far.year == near.year == timezone.localdate().year:
        refused(ask(me, f"{API}/me/leave", cl, near, reason="x"), "30 days")
        # HR may still record it for them: notice is only asked of the employee
        hr_ask = ask(hr, f"{API}/leave-requests", cl, near, reason="x", person=str(asha.id))
        assert hr_ask.status_code == 201, hr_ask.content
    assert ask(me, f"{API}/me/leave", cl, far, reason="Family").status_code == 201


def test_a_type_can_be_closed_to_people_on_probation(acme, world):  # noqa: F811
    hr, asha = world["hr"], world["asha"]
    cl = world["casual"].id
    with tenant_context(acme.id):
        type(asha).objects.filter(pk=asha.id).update(probation_ends=date(2025, 6, 30))
    assert hr.patch(f"{API}/leave-types/{cl}", {"allowed_in_probation": False}, format="json").status_code == 200
    body = {"person": str(asha.id)}
    during = ask(hr, f"{API}/leave-requests", cl, date(2025, 6, 2), **body)
    assert during.status_code == 400 and "probation" in during.content.decode()
    assert ask(hr, f"{API}/leave-requests", cl, date(2025, 7, 7), **body).status_code == 201
