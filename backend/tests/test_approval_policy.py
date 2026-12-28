"""How long each kind of request may wait, and which waiting ones are overdue."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.expenses.models import ExpenseClaim
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_expenses_and_approvals import API, claim, world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_policies_list_every_kind_and_can_be_set(acme, world):  # noqa: F811
    hr = world["hr"]
    kinds = {p["kind"]: p["sla_days"] for p in hr.get(f"{API}/approval-policies").json()}
    assert set(kinds) == {"leave", "attendance", "expense", "resignation", "document", "payroll"} and set(
        kinds.values()
    ) == {None}
    assert hr.put(f"{API}/approval-policies/expense", {"sla_days": 2}, format="json").status_code == 200
    assert hr.put(f"{API}/approval-policies/expense", {"sla_days": 0}, format="json").status_code == 400
    assert hr.put(f"{API}/approval-policies/bogus", {"sla_days": 2}, format="json").status_code == 404
    assert {p["kind"]: p["sla_days"] for p in hr.get(f"{API}/approval-policies").json()}["expense"] == 2
    assert hr.put(f"{API}/approval-policies/expense", {"sla_days": None}, format="json").json()["sla_days"] is None
    make_user(acme, "plain", roles=())
    assert (
        logged_in_client(acme, "plain")
        .put(f"{API}/approval-policies/expense", {"sla_days": 3}, format="json")
        .status_code
        == 403
    )


def test_waiting_requests_show_their_age_and_overdue_ones_come_first(acme, world):  # noqa: F811
    old, new = claim(world).json()["id"], claim(world, category="Food").json()["id"]
    with tenant_context(acme.id):
        ExpenseClaim.objects.filter(pk=old).update(created_at=timezone.now() - timedelta(days=5))
    boss = world["boss"]
    plain = boss.get(f"{API}/approvals").json()["items"]
    assert all(i["overdue"] is False for i in plain) and plain[0]["waiting_days"] >= 0
    world["hr"].put(f"{API}/approval-policies/expense", {"sla_days": 3}, format="json")
    items = boss.get(f"{API}/approvals").json()["items"]
    assert [(i["id"], i["overdue"]) for i in items] == [(old, True), (new, False)]
    assert items[0]["waiting_days"] == 5
