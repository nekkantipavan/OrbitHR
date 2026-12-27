"""Work on a day off or a holiday can earn a day of comp-off, once, granted by someone else."""

from datetime import date

import pytest

from apps.accounts.models import User
from apps.attendance.models import AttendanceDay
from apps.leave.models import Holiday, LeaveType
from apps.shifts.models import Shift
from common.tenancy import tenant_context

from .test_self_service import API, world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_working_a_holiday_earns_comp_off_once(acme, world):  # noqa: F811
    hr, asha = world["hr"], world["asha"]
    with tenant_context(acme.id):
        comp = LeaveType.objects.create(code="CO", name="Comp off", annual_days=0)
        shift = Shift.objects.get(code="GS")
        Holiday.objects.create(date=date(2025, 1, 14), name="Sankranti")
        for day, status, on in (
            (14, "present", shift),  # holiday
            (15, "present", shift),  # an ordinary working day
            (19, "half_day", None),  # day off
        ):
            AttendanceDay.objects.create(person=asha, date=date(2025, 1, day), status=status, shift=on)
    plant = hr.get(f"{API}/plants").json()[0]["id"]
    url = f"{API}/attendance/comp-off"
    listed = hr.get(f"{url}?plant={plant}&from=2025-01-01&to=2025-01-31").json()
    assert [(r["date"], r["days"], r["granted"]) for r in listed] == [
        ("2025-01-14", "1.0", False),
        ("2025-01-19", "0.5", False),
    ]
    body = {"person": str(asha.id), "date": "2025-01-14", "leave_type": str(comp.id)}
    assert hr.post(url, body, format="json").status_code == 201
    assert hr.post(url, body, format="json").status_code == 400  # already given
    assert hr.post(url, {**body, "date": "2025-01-15"}, format="json").status_code == 400
    balance = hr.get(f"{API}/people/{asha.id}/leave-balances?year=2025").json()
    rows = balance["balances"] if isinstance(balance, dict) else balance
    assert next(r for r in rows if r["leave_type"]["code"] == "CO")["remaining"] == "1.0"
    with tenant_context(acme.id):  # nobody grants their own
        User.objects.filter(pk=world["hr_user"].pk).update(person_id=asha.id)
    own = hr.post(url, {**body, "date": "2025-01-19"}, format="json")
    assert own.status_code == 403
