from datetime import date, time
from decimal import Decimal
from uuid import uuid4

import pytest

from apps.leave import services
from apps.leave.models import Holiday, LeaveRequest, LeaveType
from apps.people.models import Employment, Person
from apps.rostering.models import RosterOverride
from apps.shifts.models import Shift
from common.tenancy import tenant_context

from .conftest import make_org

pytestmark = pytest.mark.django_db

MON, TUE, WED, THU, FRI, SAT, SUN = (date(2025, 1, d) for d in range(6, 13))
USER = uuid4()
OTHER = uuid4()


@pytest.fixture
def world(acme):
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        gs = Shift.objects.create(code="GS", name="General", start_time=time(9), end_time=time(17))
        person = Person.objects.create(employee_code="E1", first_name="Asha")
        Employment.objects.create(
            person=person, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1), shift=gs
        )
        casual = LeaveType.objects.create(code="CL", name="Casual", annual_days=Decimal("12"))
        unpaid = LeaveType.objects.create(code="LOP", name="Loss of pay", is_paid=False)
    return {"plant": plant, "gs": gs, "person": person, "casual": casual, "unpaid": unpaid, "designation": designation}


def ask(w, start=MON, end=MON, leave_type=None, half_day=False, by=USER):
    return services.request_leave(
        person=w["person"], leave_type=leave_type or w["casual"], start=start, end=end, half_day=half_day,
        reason="Family function", requested_by=by,
    )  # fmt: skip


def test_leave_counts_every_scheduled_day_in_the_range(acme, world):
    with tenant_context(acme.id):
        assert services.count_days(world["person"], MON, FRI, False) == Decimal("5.0")


def test_a_day_off_on_the_roster_is_not_counted(acme, world):
    with tenant_context(acme.id):
        RosterOverride.objects.create(person=world["person"], date=WED, shift=None)
        assert services.count_days(world["person"], MON, FRI, False) == Decimal("4.0")


def test_a_company_holiday_is_not_counted_and_neither_is_one_for_another_plant(acme, world):
    from apps.org.models import Plant

    with tenant_context(acme.id):
        other = Plant.objects.create(
            legal_entity=world["plant"].legal_entity, code="P2", name="Second Plant", state="TG"
        )
        Holiday.objects.create(date=TUE, name="Founders day")  # every plant
        Holiday.objects.create(date=THU, name="Local festival", plant=other)  # not this person's plant
        assert services.count_days(world["person"], MON, FRI, False) == Decimal("4.0")


def test_a_person_with_no_schedule_has_every_day_counted(acme, world):
    with tenant_context(acme.id):
        Employment.objects.filter(person=world["person"]).update(shift=None)
        assert services.count_days(world["person"], MON, TUE, False) == Decimal("2.0")


def test_a_half_day_is_half_a_day_and_only_for_one_day(acme, world):
    with tenant_context(acme.id):
        assert services.count_days(world["person"], MON, MON, True) == Decimal("0.5")
        with pytest.raises(services.LeaveRuleError, match="one day"):
            ask(world, MON, TUE, half_day=True)


def test_a_range_with_nothing_to_count_is_refused(acme, world):
    with tenant_context(acme.id):
        Holiday.objects.create(date=MON, name="New year bridge")
        with pytest.raises(services.LeaveRuleError, match="no working days"):
            ask(world, MON, MON)


def test_dates_must_be_in_order_and_inside_a_job(acme, world):
    with tenant_context(acme.id):
        with pytest.raises(services.LeaveRuleError, match="after"):
            ask(world, TUE, MON)
        with pytest.raises(services.LeaveRuleError, match="no job"):
            ask(world, date(2023, 1, 2), date(2023, 1, 3))


def test_an_inactive_leave_type_cannot_be_used(acme, world):
    with tenant_context(acme.id):
        LeaveType.objects.filter(pk=world["casual"].pk).update(is_active=False)
        world["casual"].refresh_from_db()
        with pytest.raises(services.LeaveRuleError, match="not in use"):
            ask(world)


def test_the_balance_counts_approved_and_waiting_days_and_blocks_going_over(acme, world):
    with tenant_context(acme.id):
        first = ask(world, MON, FRI)  # 5 days, waiting
        assert services.balance(world["person"], world["casual"], 2025) == {
            "quota": Decimal("12"), "used": Decimal("0.0"), "pending": Decimal("5.0"), "remaining": Decimal("7.0"),
        }  # fmt: skip
        services.decide(first, decided_by=OTHER, approve=True, note="")
        assert services.balance(world["person"], world["casual"], 2025)["used"] == Decimal("5.0")
        with pytest.raises(services.LeaveRuleError, match="balance"):
            ask(world, date(2025, 1, 13), date(2025, 1, 24))  # 10 more days, 7 left


def test_a_type_without_a_limit_has_no_balance_check(acme, world):
    with tenant_context(acme.id):
        ask(world, date(2025, 1, 6), date(2025, 3, 28), leave_type=world["unpaid"])
        bal = services.balance(world["person"], world["unpaid"], 2025)
        assert bal["quota"] is None and bal["remaining"] is None


def test_two_requests_cannot_cover_the_same_day_but_a_rejected_one_does_not_block(acme, world):
    with tenant_context(acme.id):
        first = ask(world, MON, TUE)
        with pytest.raises(services.LeaveRuleError, match="already"):
            ask(world, TUE, WED)
        services.decide(first, decided_by=OTHER, approve=False, note="Busy week")
        ask(world, TUE, WED)  # fine now


def test_someone_else_must_decide_and_only_a_waiting_request_can_be_decided(acme, world):
    with tenant_context(acme.id):
        req = ask(world)
        with pytest.raises(services.LeaveRuleError, match="someone else"):
            services.decide(req, decided_by=USER, approve=True, note="")
        done = services.decide(req, decided_by=OTHER, approve=True, note="ok")
        assert (done.status, done.decided_by_id, done.decision_note) == ("approved", OTHER, "ok")
        with pytest.raises(services.LeaveRuleError, match="already been decided"):
            services.decide(req, decided_by=OTHER, approve=False, note="")


def test_a_waiting_or_approved_request_can_be_cancelled_but_not_a_rejected_one(acme, world):
    with tenant_context(acme.id):
        a, b = ask(world, MON, MON), ask(world, TUE, TUE)
        services.decide(b, decided_by=OTHER, approve=True, note="")
        assert services.cancel(a).status == "cancelled"
        assert services.cancel(b).status == "cancelled"
        c = ask(world, WED, WED)
        services.decide(c, decided_by=OTHER, approve=False, note="")
        with pytest.raises(services.LeaveRuleError, match="cannot be cancelled"):
            services.cancel(c)
        assert services.balance(world["person"], world["casual"], 2025)["used"] == Decimal("0.0")


def test_leave_and_holiday_lookups(acme, world):
    with tenant_context(acme.id):
        assert services.approved_leave_on(world["person"], MON) is None
        req = ask(world, MON, TUE)
        assert services.approved_leave_on(world["person"], MON) is None  # waiting does not count
        services.decide(req, decided_by=OTHER, approve=True, note="")
        assert services.approved_leave_on(world["person"], TUE).id == req.id
        assert services.approved_leave_on(world["person"], WED) is None
        Holiday.objects.create(date=FRI, name="Fest")
        assert services.holiday_on(world["plant"].id, FRI).name == "Fest"
        assert services.holiday_on(world["plant"].id, SAT) is None


def test_the_signal_tells_listeners_which_days_changed(acme, world):
    seen = []
    receiver = lambda sender, **kw: seen.append((kw["person_id"], kw["start"], kw["end"]))  # noqa: E731
    services.leave_changed.connect(receiver, weak=False)
    try:
        with tenant_context(acme.id):
            req = ask(world, MON, TUE)
            assert seen == []  # waiting leave changes no day
            services.decide(req, decided_by=OTHER, approve=True, note="")
            services.cancel(req)
        assert seen == [(world["person"].id, MON, TUE), (world["person"].id, MON, TUE)]
    finally:
        services.leave_changed.disconnect(receiver)
    assert LeaveRequest.objects.count() >= 0
