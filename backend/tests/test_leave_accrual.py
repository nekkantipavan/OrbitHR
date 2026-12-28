"""Monthly accrual: a leave type can give its yearly days one twelfth per month instead of all on 1 January."""

from datetime import date
from decimal import Decimal

import pytest

from apps.leave import services
from apps.leave.models import LeaveType
from common.tenancy import tenant_context

from .test_leave_services import USER, world  # noqa: F401

pytestmark = pytest.mark.django_db


def monthly(acme):
    with tenant_context(acme.id):
        return LeaveType.objects.create(code="EL", name="Earned", annual_days=Decimal("12"), accrual="monthly")


def test_a_monthly_type_has_a_twelfth_for_each_month_so_far(acme, world):  # noqa: F811
    el = monthly(acme)
    with tenant_context(acme.id):
        person = world["person"]  # joined before the year
        assert services.balance(person, el, 2025, on=date(2025, 3, 20))["quota"] == Decimal("3.0")
        assert services.balance(person, el, 2025, on=date(2025, 12, 1))["quota"] == Decimal("12.0")
        assert services.balance(person, el, 2025, on=date(2026, 2, 1))["quota"] == Decimal(
            "12.0"
        )  # a past year is full
        assert services.balance(person, el, 2025, on=date(2024, 12, 1))["quota"] == Decimal("0.0")  # not started


def test_a_joiner_earns_from_the_month_they_joined(acme, world):  # noqa: F811
    el = monthly(acme)
    with tenant_context(acme.id):
        person = world["person"]
        person.joined_on = date(2025, 9, 15)
        person.save(update_fields=["joined_on"])
        assert services.balance(person, el, 2025, on=date(2025, 12, 31))["quota"] == Decimal("4.0")  # Sep to Dec
        assert services.balance(person, el, 2025, on=date(2025, 8, 1))["quota"] == Decimal("0.0")


def test_a_yearly_type_is_unchanged_and_a_request_is_limited_to_what_is_earned(acme, world):  # noqa: F811
    el = monthly(acme)
    with tenant_context(acme.id):
        person = world["person"]
        assert services.balance(person, world["casual"], 2025, on=date(2025, 1, 6))["quota"] == Decimal("12")
        # in January only one twelfth is earned: one day is fine, two are not
        services.request_leave(
            person=person, leave_type=el, start=date(2025, 1, 6), end=date(2025, 1, 6), half_day=False,
            reason="x", requested_by=USER,
        )  # fmt: skip
        with pytest.raises(services.LeaveRuleError, match="Not enough leave balance"):
            services.request_leave(
                person=person, leave_type=el, start=date(2025, 1, 7), end=date(2025, 1, 7), half_day=False,
                reason="x", requested_by=USER,
            )  # fmt: skip
