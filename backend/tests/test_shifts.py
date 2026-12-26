from datetime import date, time

import pytest

from apps.core.models import AuditLog
from apps.people.models import Person
from apps.shifts import services
from apps.shifts.models import RotationPattern, Shift
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user
from .test_employee_record import viewer_client

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(acme):
    make_user(acme)
    return logged_in_client(acme)


def make_shift(tenant, code="SS", **extra):
    with tenant_context(tenant.id):
        return Shift.objects.create(code=code, name=extra.pop("name", f"{code} shift"), **extra)


def test_a_company_can_define_its_own_shift(admin):
    response = admin.post(
        "/api/v1/shifts",
        {"code": "n1", "name": "Night", "start_time": "22:00", "end_time": "06:00", "colour": "#112233"},
        format="json",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["code"] == "N1" and body["ends_next_day"] is True and body["is_active"] is True


def test_times_may_be_left_empty_but_not_half_filled(admin):
    assert admin.post("/api/v1/shifts", {"code": "GS", "name": "General"}, format="json").status_code == 201
    half = admin.post("/api/v1/shifts", {"code": "X1", "name": "X", "start_time": "09:00"}, format="json")
    assert half.status_code == 400


@pytest.mark.parametrize("code", ["", "TOOLONG1", "S S", "S-1"])
def test_bad_codes_are_refused(admin, code):
    assert admin.post("/api/v1/shifts", {"code": code, "name": "X"}, format="json").status_code == 400


def test_a_bad_colour_is_refused(admin):
    assert admin.post("/api/v1/shifts", {"code": "A", "name": "A", "colour": "red"}, format="json").status_code == 400


def test_codes_are_unique_per_company_but_two_companies_can_both_have_ss(acme, globex, admin):
    make_shift(acme, "SS")
    assert admin.post("/api/v1/shifts", {"code": "ss", "name": "Again"}, format="json").status_code == 400
    make_shift(globex, "SS")  # another company: allowed
    assert admin.get("/api/v1/shifts").json()[0]["code"] == "SS" and len(admin.get("/api/v1/shifts").json()) == 1


def test_a_shift_is_edited_or_deactivated_never_deleted(acme, admin):
    shift = make_shift(acme, "SS")
    changed = admin.patch(
        f"/api/v1/shifts/{shift.id}", {"start_time": "06:00", "end_time": "14:00", "is_active": False}, format="json"
    )
    assert changed.status_code == 200 and changed.json()["is_active"] is False
    assert admin.delete(f"/api/v1/shifts/{shift.id}").status_code == 403
    with tenant_context(acme.id):
        assert Shift.objects.get(pk=shift.pk).start_time == time(6, 0)
        entry = AuditLog.objects.get(action="shifts.shift.update")
    assert set(entry.changes["fields"]) == {"start_time", "end_time", "is_active"}


def test_viewers_can_read_shifts_but_not_change_them(acme):
    shift = make_shift(acme, "SS")
    viewer = viewer_client(acme)
    assert viewer.get("/api/v1/shifts").status_code == 200
    assert viewer.post("/api/v1/shifts", {"code": "Z", "name": "Z"}, format="json").status_code == 403
    assert viewer.patch(f"/api/v1/shifts/{shift.id}", {"name": "Hacked"}, format="json").status_code == 403


def test_another_company_cannot_see_or_change_my_shift(acme, globex):
    shift = make_shift(acme, "SS")
    make_user(globex, "hr")
    other = logged_in_client(globex)
    assert other.get("/api/v1/shifts").json() == []
    assert other.patch(f"/api/v1/shifts/{shift.id}", {"name": "Hacked"}, format="json").status_code == 404


def test_a_rotation_pattern_keeps_its_steps_in_order(acme, admin):
    ss, ms = make_shift(acme, "SS"), make_shift(acme, "MS")
    created = admin.post(
        "/api/v1/rotation-patterns", {"name": "Swap", "steps": [str(ss.id), str(ms.id)]}, format="json"
    )
    assert created.status_code == 201, created.content
    assert [s["code"] for s in created.json()["step_shifts"]] == ["SS", "MS"]
    changed = admin.patch(
        f"/api/v1/rotation-patterns/{created.json()['id']}",
        {"steps": [str(ms.id), str(ms.id), str(ss.id)]},
        format="json",
    )
    assert [s["code"] for s in changed.json()["step_shifts"]] == ["MS", "MS", "SS"]


def test_a_pattern_needs_steps_and_only_my_companys_shifts(acme, globex, admin):
    foreign = make_shift(globex, "SS")
    assert admin.post("/api/v1/rotation-patterns", {"name": "Empty", "steps": []}, format="json").status_code == 400
    refused = admin.post("/api/v1/rotation-patterns", {"name": "X", "steps": [str(foreign.id)]}, format="json")
    assert refused.status_code == 400


def test_viewers_cannot_change_patterns(acme):
    ss = make_shift(acme, "SS")
    body = {"name": "X", "steps": [str(ss.id)]}
    assert viewer_client(acme).post("/api/v1/rotation-patterns", body, format="json").status_code == 403


def test_default_shifts_are_only_added_to_a_company_that_has_none(acme):
    with tenant_context(acme.id):
        services.ensure_default_shifts()
        Shift.objects.filter(code="GS").update(name="Renamed")
        services.ensure_default_shifts()
        assert Shift.objects.count() == 3 and Shift.objects.get(code="GS").name == "Renamed"


def test_a_job_takes_a_fixed_shift_or_a_rotation_but_not_both(acme, admin):
    plant, _dept, designation = make_org(acme)
    ss = make_shift(acme, "SS")
    with tenant_context(acme.id):
        person = Person.objects.create(employee_code="E-1", first_name="Asha")
        pattern = RotationPattern.objects.create(name="Swap")
        services.set_steps(pattern, [ss])
    base = {"designation": str(designation.id), "plant": str(plant.id)}
    url = f"/api/v1/people/{person.id}/employment"

    both = admin.post(
        url,
        {
            **base,
            "effective_from": "2025-01-01",
            "shift": str(ss.id),
            "rotation_pattern": str(pattern.id),
            "rotation_start": "2025-01-06",
        },
        format="json",
    )
    assert both.status_code == 400
    no_start = admin.post(
        url, {**base, "effective_from": "2025-01-01", "rotation_pattern": str(pattern.id)}, format="json"
    )
    assert no_start.status_code == 400 and "rotation_start" in no_start.json()

    ok = admin.post(
        url,
        {**base, "effective_from": "2025-01-01", "rotation_pattern": str(pattern.id), "rotation_start": "2025-01-06"},
        format="json",
    )
    assert ok.status_code == 201, ok.content
    job = ok.json()["current_job"]
    assert job["rotation_pattern"]["name"] == "Swap" and job["rotation_start"] == "2025-01-06" and job["shift"] is None


def test_an_inactive_shift_cannot_be_given_to_a_job(acme, admin):
    plant, _dept, designation = make_org(acme)
    old = make_shift(acme, "OLD", is_active=False)
    with tenant_context(acme.id):
        person = Person.objects.create(employee_code="E-1", first_name="Asha")
    response = admin.post(
        f"/api/v1/people/{person.id}/employment",
        {
            "effective_from": date(2025, 1, 1).isoformat(),
            "designation": str(designation.id),
            "plant": str(plant.id),
            "shift": str(old.id),
        },
        format="json",
    )
    assert response.status_code == 400
