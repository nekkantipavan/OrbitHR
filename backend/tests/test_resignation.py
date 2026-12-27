"""An employee resigns, someone else decides, and approval puts them on notice."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from common.tenancy import tenant_context

from .conftest import logged_in_client
from .test_self_service import API, world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_resign_then_approve(acme, world):  # noqa: F811
    hr, asha = world["hr"], world["asha"]
    with tenant_context(acme.id):
        User.objects.filter(pk=world["staff"].pk).update(person_id=asha.id)
    me = logged_in_client(acme, "asha")
    today = timezone.localdate()
    body = {"last_working_day": str(today + timedelta(30)), "reason": "Moving home"}

    assert me.get(f"{API}/me/resignation").json() == {"latest": None}
    assert me.post(f"{API}/me/resignation", {**body, "last_working_day": str(today - timedelta(1))}).status_code == 400
    assert me.post(f"{API}/me/resignation", body, format="json").status_code == 201
    assert me.post(f"{API}/me/resignation", body, format="json").status_code == 400  # one at a time
    assert me.get(f"{API}/resignations").status_code == 403

    waiting = hr.get(f"{API}/approvals").json()["items"]
    assert [w["kind"] for w in waiting] == ["resignation"]
    rid = hr.get(f"{API}/resignations").json()[0]["id"]
    agreed = str(today + timedelta(45))
    done = hr.post(f"{API}/resignations/{rid}/decide", {"approve": True, "last_working_day": agreed}, format="json")
    assert done.status_code == 200 and done.json()["status"] == "approved"
    person = hr.get(f"{API}/people/{asha.id}").json()
    assert person["status"] == "notice"
    assert hr.post(f"{API}/resignations/{rid}/decide", {"approve": False}, format="json").status_code == 400


def test_it_can_be_withdrawn_and_nobody_decides_their_own(acme, world):  # noqa: F811
    hr, asha = world["hr"], world["asha"]
    with tenant_context(acme.id):
        User.objects.filter(pk=world["hr_user"].pk).update(person_id=asha.id)
    body = {"last_working_day": str(timezone.localdate() + timedelta(30))}
    assert hr.post(f"{API}/me/resignation", body, format="json").status_code == 201
    rid = hr.get(f"{API}/resignations").json()[0]["id"]
    assert hr.post(f"{API}/resignations/{rid}/decide", {"approve": True}, format="json").status_code == 403
    assert hr.post(f"{API}/me/resignation/withdraw").status_code == 200
    assert hr.get(f"{API}/me/resignation").json()["latest"]["status"] == "withdrawn"
