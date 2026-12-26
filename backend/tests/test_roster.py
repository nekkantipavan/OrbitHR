from datetime import date

import pytest

from apps.core.models import AuditLog
from apps.people import services as people
from apps.people.models import Employment, Person
from apps.rostering import services
from apps.shifts import services as shift_services
from apps.shifts.models import RotationPattern, Shift
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user
from .test_employee_record import viewer_client

pytestmark = pytest.mark.django_db

MON = date(2025, 1, 6)  # a Monday


@pytest.fixture
def world(acme):
    """A plant with a crew on the weekly SS/MS swap (starting SS), a second crew starting MS, a GS worker, and a
    worker with no shift. Everyone joined well before MON."""
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        shift_services.ensure_default_shifts()
        ss, ms, gs = (Shift.objects.get(code=c) for c in ("SS", "MS", "GS"))
        swap = RotationPattern.objects.get()
        out = {}
        for code, kwargs in {
            "A": {"rotation_pattern": swap, "rotation_start": MON},
            "B": {"rotation_pattern": swap, "rotation_start": date(2025, 1, 13)},  # one week later: starts at MS
            "G": {"shift": gs},
            "N": {},
        }.items():
            person = Person.objects.create(employee_code=f"E-{code}", first_name=code)
            Employment.objects.create(
                person=person,
                designation=designation,
                plant=plant,
                org_unit=dept,
                valid_from=date(2024, 1, 1),
                **kwargs,
            )
            out[code] = person
    return {"tenant": acme, "plant": plant, "people": out, "ss": ss, "ms": ms, "gs": gs, "designation": designation}


def codes(row):
    return [c["shift"]["code"] if c["shift"] else None for c in row["days"]]


# --- the schedule rules -------------------------------------------------------------------------------------------


def test_a_rotation_moves_one_step_each_week_and_repeats(world):
    with tenant_context(world["tenant"].id):
        job = Employment.objects.get(person=world["people"]["A"])
        job = services.jobs_between(MON, MON, person=world["people"]["A"]).get()
        weekly = [services.scheduled(job, date(2025, 1, 6 + 7 * w)).shift.code for w in range(4)]
    assert weekly == ["SS", "MS", "SS", "MS"]


def test_every_day_of_a_week_belongs_to_that_weeks_step_including_sunday(world):
    with tenant_context(world["tenant"].id):
        job = services.jobs_between(MON, MON, person=world["people"]["A"]).get()
        week = [services.scheduled(job, date(2025, 1, 6 + d)).shift.code for d in range(7)]
        next_monday = services.scheduled(job, date(2025, 1, 13)).shift.code
    assert week == ["SS"] * 7 and next_monday == "MS"


def test_weeks_before_the_start_date_follow_the_same_cycle(world):
    with tenant_context(world["tenant"].id):
        job = services.jobs_between(MON, MON, person=world["people"]["A"]).get()
        assert services.scheduled(job, date(2024, 12, 30)).shift.code == "MS"  # one week before the start
        assert services.scheduled(job, date(2024, 12, 23)).shift.code == "SS"


def test_a_fixed_shift_and_no_shift(world):
    with tenant_context(world["tenant"].id):
        g = services.jobs_between(MON, MON, person=world["people"]["G"]).get()
        n = services.jobs_between(MON, MON, person=world["people"]["N"]).get()
        assert services.scheduled(g, MON).shift.code == "GS" and services.scheduled(g, MON).source == "fixed"
        assert services.scheduled(n, MON).shift is None


# --- the weekly roster API ----------------------------------------------------------------------------------------


@pytest.fixture
def admin(world):
    make_user(world["tenant"])
    return logged_in_client(world["tenant"])


def roster(client, world, week="2025-01-08"):  # a Wednesday: the API snaps to that week's Monday
    return client.get(f"/api/v1/roster?plant={world['plant'].id}&week={week}")


def test_the_roster_lists_each_person_for_seven_days(admin, world):
    body = roster(admin, world).json()
    assert body["week_start"] == "2025-01-06" and len(body["days"]) == 7
    rows = {r["person"]["employee_code"]: r for r in body["rows"]}
    assert set(rows) == {"E-A", "E-B", "E-G", "E-N"}
    assert codes(rows["E-A"]) == ["SS"] * 7 and codes(rows["E-B"]) == ["MS"] * 7
    assert codes(rows["E-G"]) == ["GS"] * 7 and codes(rows["E-N"]) == [None] * 7
    assert rows["E-A"]["days"][0]["source"] == "rotation" and rows["E-G"]["days"][0]["source"] == "fixed"
    nxt = {r["person"]["employee_code"]: r for r in roster(admin, world, "2025-01-13").json()["rows"]}
    assert codes(nxt["E-A"]) == ["MS"] * 7 and codes(nxt["E-B"]) == ["SS"] * 7


def test_a_day_override_beats_the_schedule_and_can_be_a_day_off(admin, world):
    a = world["people"]["A"]
    body = {"person": str(a.id), "date": "2025-01-08", "shift": str(world["gs"].id), "reason": "cover"}
    assert admin.put("/api/v1/roster/overrides", body, format="json").status_code == 200
    off = {"person": str(a.id), "date": "2025-01-09", "shift": None}
    assert admin.put("/api/v1/roster/overrides", off, format="json").status_code == 200
    row = next(r for r in roster(admin, world).json()["rows"] if r["person"]["employee_code"] == "E-A")
    assert codes(row) == ["SS", "SS", "GS", None, "SS", "SS", "SS"]
    assert row["days"][2]["source"] == "override" and row["days"][3]["source"] == "override"


def test_clearing_an_override_returns_to_the_schedule(acme, admin, world):
    a = world["people"]["A"]
    admin.put("/api/v1/roster/overrides", {"person": str(a.id), "date": "2025-01-08", "shift": None}, format="json")
    assert admin.delete(f"/api/v1/roster/overrides?person={a.id}&date=2025-01-08").status_code == 204
    row = next(r for r in roster(admin, world).json()["rows"] if r["person"]["employee_code"] == "E-A")
    assert codes(row) == ["SS"] * 7
    assert admin.delete(f"/api/v1/roster/overrides?person={a.id}&date=2025-01-08").status_code == 404
    with tenant_context(acme.id):
        assert list(
            AuditLog.objects.filter(action__startswith="roster.override")
            .order_by("created_at")
            .values_list("action", flat=True)
        ) == [
            "roster.override.set",
            "roster.override.clear",
        ]


def test_an_override_needs_a_job_on_that_date_and_an_active_shift(admin, world):
    a = world["people"]["A"]
    before_joining = {"person": str(a.id), "date": "2023-01-02", "shift": None}
    assert admin.put("/api/v1/roster/overrides", before_joining, format="json").status_code == 400
    with tenant_context(world["tenant"].id):
        Shift.objects.filter(code="GS").update(is_active=False)
    inactive = {"person": str(a.id), "date": "2025-01-08", "shift": str(world["gs"].id)}
    assert admin.put("/api/v1/roster/overrides", inactive, format="json").status_code == 400


def test_a_mid_week_job_change_moves_the_person_between_plants(acme, admin, world):
    with tenant_context(acme.id):
        from apps.org.models import Plant

        other = Plant.objects.create(legal_entity=world["plant"].legal_entity, code="P2", name="Second", state="TG")
        people.change_employment(
            world["people"]["G"],
            effective_from=date(2025, 1, 9),
            designation=world["designation"],
            plant=other,
            shift=world["ms"],
        )
    mine = {r["person"]["employee_code"]: r for r in roster(admin, world).json()["rows"]}
    assert [c["in_plant"] for c in mine["E-G"]["days"]] == [True, True, True, False, False, False, False]
    there = admin.get(f"/api/v1/roster?plant={other.id}&week=2025-01-06").json()
    assert codes(there["rows"][0]) == [None, None, None, "MS", "MS", "MS", "MS"]


def test_people_who_have_left_are_not_rostered(acme, admin, world):
    with tenant_context(acme.id):
        Person.objects.filter(pk=world["people"]["G"].pk).update(status="exited")
    assert "E-G" not in {r["person"]["employee_code"] for r in roster(admin, world).json()["rows"]}


def test_shift_on_gives_one_persons_expected_shift(acme, world):
    with tenant_context(acme.id):
        assert services.shift_on(world["people"]["B"], date(2025, 1, 8)).shift.code == "MS"
        assert services.shift_on(world["people"]["B"], date(2020, 1, 1)).shift is None  # before they had a job


def test_the_roster_needs_a_valid_plant_and_week(admin, world):
    assert admin.get("/api/v1/roster").status_code == 400
    assert admin.get(f"/api/v1/roster?plant={world['plant'].id}&week=nonsense").status_code == 400


def test_viewers_see_the_roster_but_cannot_change_it(acme, world):
    viewer = viewer_client(acme)
    assert roster(viewer, world).status_code == 200
    body = {"person": str(world["people"]["A"].id), "date": "2025-01-08", "shift": None}
    assert viewer.put("/api/v1/roster/overrides", body, format="json").status_code == 403


def test_another_company_cannot_read_my_roster_or_override_my_people(globex, world):
    make_user(globex, "hr")
    other = logged_in_client(globex)
    assert roster(other, world).status_code == 404
    body = {"person": str(world["people"]["A"].id), "date": "2025-01-08", "shift": None}
    assert other.put("/api/v1/roster/overrides", body, format="json").status_code == 400
