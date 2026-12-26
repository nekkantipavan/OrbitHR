from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from apps.attendance import services
from apps.attendance.models import AttendanceDay, Badge, Device, Punch, Regularisation
from apps.core.models import AuditLog
from apps.people.models import Employment, Person
from apps.shifts.models import Shift
from common.tenancy import tenant_context

from .conftest import PASSWORD, logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

IST = ZoneInfo("Asia/Kolkata")
MON = date(2025, 1, 6)
API = "/api/v1"


def at(day, hh, mm=0):
    return datetime.combine(day, time(hh, mm), tzinfo=IST)


@pytest.fixture
def plant_world(acme):
    make_user(acme)  # the default administrator, 'hr'
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        gs = Shift.objects.create(code="GS", name="General", start_time=time(9), end_time=time(17))
        people = []
        for code in ("E1", "E2"):
            p = Person.objects.create(employee_code=code, first_name=code)
            Employment.objects.create(
                person=p, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1), shift=gs
            )
            Badge.objects.create(person=p, badge_id=f"B-{code}")
            people.append(p)
    return {"plant": plant, "gs": gs, "people": people}


def punch(acme, person, when, uid):
    with tenant_context(acme.id):
        services.record_punch(
            uid=uid, device_code="gate-1", badge_id=f"B-{person.employee_code}", method="rfid", punched_at=when,
            received_at=when,
        )  # fmt: skip


def test_the_daily_list_shows_everyone_at_the_plant_with_their_day(acme, plant_world):
    e1, e2 = plant_world["people"]
    punch(acme, e1, at(MON, 9, 0), "a")
    punch(acme, e1, at(MON, 17, 45), "b")
    punch(acme, e2, at(MON, 9, 30), "c")  # forgot to punch out
    response = logged_in_client(acme).get(
        f"{API}/attendance", {"plant": str(plant_world["plant"].id), "date": "2025-01-06"}
    )
    assert response.status_code == 200
    body = response.json()
    rows = {r["person"]["employee_code"]: r for r in body["rows"]}
    assert rows["E1"]["status"] == "present" and rows["E1"]["overtime_minutes"] == 45
    assert rows["E2"]["status"] == "missing_punch" and rows["E2"]["late_minutes"] == 0
    assert body["summary"] == {
        "present": 1,
        "half_day": 0,
        "absent": 0,
        "off": 0,
        "missing_punch": 1,
        "leave": 0,
        "holiday": 0,
        "not_processed": 0,
    }


def test_a_person_whose_day_has_not_been_worked_out_shows_as_not_processed_until_the_day_is_processed(
    acme, plant_world
):
    client = logged_in_client(acme)
    query = {"plant": str(plant_world["plant"].id), "date": "2025-01-06"}
    rows = client.get(f"{API}/attendance", query).json()["rows"]
    assert {r["status"] for r in rows} == {"not_processed"}
    response = client.post(f"{API}/attendance/process", {"plant": query["plant"], "date": "2025-01-06"}, format="json")
    assert response.status_code == 200 and response.json()["people"] == 2
    assert {r["status"] for r in client.get(f"{API}/attendance", query).json()["rows"]} == {"absent"}


def test_attendance_needs_a_plant_and_a_valid_date(acme, plant_world):
    client = logged_in_client(acme)
    assert client.get(f"{API}/attendance").status_code == 400
    assert client.get(f"{API}/attendance", {"plant": str(plant_world["plant"].id), "date": "soon"}).status_code == 400
    assert client.post(f"{API}/attendance/process", {"date": "2025-01-06"}, format="json").status_code == 400


def test_one_persons_attendance_over_a_range(acme, plant_world):
    e1 = plant_world["people"][0]
    punch(acme, e1, at(MON, 9, 0), "a")
    punch(acme, e1, at(MON, 17, 0), "b")
    response = logged_in_client(acme).get(
        f"{API}/people/{e1.id}/attendance", {"from": "2025-01-06", "to": "2025-01-08"}
    )
    assert response.status_code == 200
    days = response.json()["days"]
    assert days[0]["date"] == "2025-01-06"
    assert days[0]["status"] == "present" and days[0]["shift"]["code"] == "GS"
    assert (
        logged_in_client(acme)
        .get(f"{API}/people/{e1.id}/attendance", {"from": "2025-01-09", "to": "2025-01-08"})
        .status_code
        == 400
    )


def test_the_overtime_report_adds_up_each_person(acme, plant_world):
    e1, e2 = plant_world["people"]
    for day_offset in (0, 1):
        day = date(2025, 1, 6 + day_offset)
        punch(acme, e1, at(day, 9, 0), f"in{day_offset}")
        punch(acme, e1, at(day, 18, 0), f"out{day_offset}")  # 60 minutes extra each day
    punch(acme, e2, at(MON, 9, 0), "x")
    punch(acme, e2, at(MON, 17, 0), "y")
    response = logged_in_client(acme).get(
        f"{API}/attendance/overtime", {"plant": str(plant_world["plant"].id), "from": "2025-01-06", "to": "2025-01-12"}
    )
    assert response.status_code == 200
    rows = response.json()["rows"]
    assert [(r["person"]["employee_code"], r["overtime_minutes"], r["days"]) for r in rows] == [("E1", 120, 2)]


def test_requesting_a_correction_and_having_someone_else_approve_it(acme, plant_world):
    e1 = plant_world["people"][0]
    punch(acme, e1, at(MON, 9, 0), "a")  # no out punch
    make_user(acme, "clerk", roles=("hr_admin",))
    requester, approver = logged_in_client(acme), logged_in_client(acme, "clerk")
    created = requester.post(
        f"{API}/regularisations",
        {"person": str(e1.id), "date": "2025-01-06", "requested_in": at(MON, 9, 0).isoformat(),
         "requested_out": at(MON, 17, 0).isoformat(), "reason": "Forgot to punch out"},
        format="json",
    )  # fmt: skip
    assert created.status_code == 201 and created.json()["status"] == "pending"
    reg_id = created.json()["id"]
    with tenant_context(acme.id):
        assert AttendanceDay.objects.get(person=e1, date=MON).status == "missing_punch"  # pending changes nothing

    assert (
        requester.post(f"{API}/regularisations/{reg_id}/decide", {"decision": "approve"}, format="json").status_code
        == 403
    )
    done = approver.post(f"{API}/regularisations/{reg_id}/decide", {"decision": "approve", "note": "ok"}, format="json")
    assert done.status_code == 200 and done.json()["status"] == "approved"
    with tenant_context(acme.id):
        day = AttendanceDay.objects.get(person=e1, date=MON)
        assert (day.status, day.worked_minutes, day.regularised) == ("present", 480, True)
        actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"attendance.regularisation.request", "attendance.regularisation.approve"} <= actions
    assert (
        approver.post(f"{API}/regularisations/{reg_id}/decide", {"decision": "reject"}, format="json").status_code
        == 400
    )


def test_a_rejected_correction_leaves_the_day_as_it_was(acme, plant_world):
    e1 = plant_world["people"][0]
    punch(acme, e1, at(MON, 9, 0), "a")
    make_user(acme, "clerk")
    created = logged_in_client(acme).post(
        f"{API}/regularisations",
        {"person": str(e1.id), "date": "2025-01-06", "requested_in": at(MON, 9, 0).isoformat(),
         "requested_out": at(MON, 17, 0).isoformat(), "reason": "Forgot"},
        format="json",
    )  # fmt: skip
    done = logged_in_client(acme, "clerk").post(
        f"{API}/regularisations/{created.json()['id']}/decide",
        {"decision": "reject", "note": "No record"},
        format="json",
    )
    assert done.json()["status"] == "rejected"
    with tenant_context(acme.id):
        assert AttendanceDay.objects.get(person=e1, date=MON).status == "missing_punch"


def test_correction_rules(acme, plant_world):
    e1 = plant_world["people"][0]
    client = logged_in_client(acme)
    body = {"person": str(e1.id), "date": "2025-01-06", "requested_in": at(MON, 9, 0).isoformat(),
            "requested_out": at(MON, 17, 0).isoformat(), "reason": "Forgot"}  # fmt: skip
    assert (
        client.post(
            f"{API}/regularisations", {**body, "requested_out": body["requested_in"]}, format="json"
        ).status_code
        == 400
    )
    assert client.post(f"{API}/regularisations", {**body, "reason": ""}, format="json").status_code == 400
    assert (
        client.post(f"{API}/regularisations", {**body, "date": "2023-01-02"}, format="json").status_code == 400
    )  # no job
    assert client.post(f"{API}/regularisations", body, format="json").status_code == 201
    assert client.post(f"{API}/regularisations", body, format="json").status_code == 400  # one open request per day
    pending = client.get(f"{API}/regularisations", {"status": "pending"}).json()
    assert len(pending) == 1 and pending[0]["person"]["employee_code"] == "E1"


def test_badges_can_be_assigned_and_stopped_and_one_badge_cannot_belong_to_two_people(acme, plant_world):
    e1, e2 = plant_world["people"]
    client = logged_in_client(acme)
    punch_before = {"uid": "early", "device_code": "gate-1", "badge_id": "B-NEW", "method": "rfid"}
    with tenant_context(acme.id):
        services.record_punch(**punch_before, punched_at=at(MON, 9, 0), received_at=at(MON, 9, 0))
    added = client.post(f"{API}/people/{e1.id}/badges", {"badge_id": "B-NEW"}, format="json")
    assert added.status_code == 201
    with tenant_context(acme.id):
        assert Punch.objects.get(punch_uid="early").person_id == e1.id  # the earlier punch found its owner
    assert client.post(f"{API}/people/{e2.id}/badges", {"badge_id": "B-NEW"}, format="json").status_code == 400
    listed = client.get(f"{API}/people/{e1.id}/badges").json()
    assert {b["badge_id"] for b in listed} == {"B-E1", "B-NEW"}
    stopped = client.post(f"{API}/badges/{added.json()['id']}/deactivate")
    assert stopped.status_code == 200 and stopped.json()["is_active"] is False
    assert client.post(f"{API}/people/{e2.id}/badges", {"badge_id": "B-NEW"}, format="json").status_code == 201


def test_unmatched_punches_are_listed_for_follow_up(acme, plant_world):
    with tenant_context(acme.id):
        services.record_punch(
            uid="lost",
            device_code="gate-1",
            badge_id="B-777",
            method="rfid",
            punched_at=at(MON, 9, 0),
            received_at=at(MON, 9, 0),
        )
    rows = logged_in_client(acme).get(f"{API}/attendance/unmatched-punches").json()
    assert [(r["badge_id"], r["device_code"]) for r in rows] == [("B-777", "gate-1")]


def test_devices_and_policy_are_managed_in_the_app(acme, plant_world):
    client = logged_in_client(acme)
    plant = str(plant_world["plant"].id)
    created = client.post(f"{API}/devices", {"code": "gate-1", "name": "Main gate", "plant": plant}, format="json")
    assert created.status_code == 201 and created.json()["last_seen_at"] is None
    assert (
        client.post(f"{API}/devices", {"code": "gate-1", "name": "Again", "plant": plant}, format="json").status_code
        == 400
    )
    assert (
        client.patch(f"{API}/devices/{created.json()['id']}", {"is_active": False}, format="json").json()["is_active"]
        is False
    )
    assert len(client.get(f"{API}/devices").json()) == 1

    assert client.get(f"{API}/attendance/policy").json()["grace_minutes"] == 10
    changed = client.patch(
        f"{API}/attendance/policy", {"grace_minutes": 5, "overtime_after_minutes": 60}, format="json"
    )
    assert changed.status_code == 200 and changed.json()["grace_minutes"] == 5
    assert (
        client.patch(f"{API}/attendance/policy", {"half_day_minutes": 500}, format="json").status_code == 400
    )  # above a full day
    assert client.patch(f"{API}/attendance/policy", {"grace_minutes": -1}, format="json").status_code == 400


def test_a_viewer_can_look_but_not_change_anything(acme, plant_world):
    e1 = plant_world["people"][0]
    make_user(acme, "viewer", roles=("viewer",))
    viewer = logged_in_client(acme, "viewer")
    plant = str(plant_world["plant"].id)
    assert viewer.get(f"{API}/attendance", {"plant": plant, "date": "2025-01-06"}).status_code == 200
    assert viewer.get(f"{API}/devices").status_code == 200
    assert viewer.get(f"{API}/attendance/policy").status_code == 200
    assert (
        viewer.post(f"{API}/attendance/process", {"plant": plant, "date": "2025-01-06"}, format="json").status_code
        == 403
    )
    assert viewer.patch(f"{API}/attendance/policy", {"grace_minutes": 1}, format="json").status_code == 403
    assert viewer.post(f"{API}/devices", {"code": "x", "name": "x", "plant": plant}, format="json").status_code == 403
    assert viewer.post(f"{API}/people/{e1.id}/badges", {"badge_id": "Z"}, format="json").status_code == 403
    assert viewer.post(f"{API}/regularisations", {}, format="json").status_code == 403


def test_a_person_with_no_role_sees_nothing_and_nobody_sees_another_company(acme, globex, plant_world):
    make_user(acme, "nobody", roles=())
    assert logged_in_client(acme, "nobody").get(f"{API}/attendance/unmatched-punches").status_code == 403
    make_user(globex, "other")
    other = logged_in_client(globex, "other")
    e1 = plant_world["people"][0]
    assert other.get(f"{API}/people/{e1.id}/attendance", {"from": "2025-01-06", "to": "2025-01-07"}).status_code == 404
    assert (
        other.get(f"{API}/attendance", {"plant": str(plant_world["plant"].id), "date": "2025-01-06"}).status_code == 404
    )
    assert other.get(f"{API}/devices").json() == []
    with tenant_context(acme.id):
        Device.objects.create(code="gate-1", name="Main", plant=plant_world["plant"])
        Regularisation.objects.none()
    assert other.get(f"{API}/devices").json() == []
    assert PASSWORD


def test_the_report_totals_each_person_over_a_range(acme, plant_world):
    e1, e2 = plant_world["people"]
    punch(acme, e1, at(MON, 9, 0), "r1")
    punch(acme, e1, at(MON, 17, 45), "r2")
    punch(acme, e2, at(MON, 9, 30), "r3")  # forgot to punch out
    plant = str(plant_world["plant"].id)
    response = logged_in_client(acme).get(
        f"{API}/attendance/report", {"plant": plant, "from": "2025-01-06", "to": "2025-01-12"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["days"] == 7
    rows = {r["person"]["employee_code"]: r for r in body["rows"]}
    assert set(rows) == {"E1", "E2"}
    assert rows["E1"]["present"] == 1
    assert rows["E1"]["marked"] == sum(
        rows["E1"][k] for k in ("present", "half_day", "absent", "off", "missing_punch", "leave", "holiday")
    )
    assert rows["E2"]["missing_punch"] == 1 and rows["E2"]["present"] == 0
    assert body["totals"]["present"] == 1 and body["totals"]["missing_punch"] == 1 and body["totals"]["staff"] == 2


def test_the_report_lists_people_with_no_marks_and_refuses_a_bad_range(acme, plant_world):
    plant = str(plant_world["plant"].id)
    client = logged_in_client(acme)
    quiet = client.get(f"{API}/attendance/report", {"plant": plant, "from": "2025-02-03", "to": "2025-02-09"}).json()
    assert [r["marked"] for r in quiet["rows"]] == [0, 0]
    assert (
        client.get(f"{API}/attendance/report", {"plant": plant, "from": "2025-02-09", "to": "2025-02-03"}).status_code
        == 400
    )
    assert client.get(f"{API}/attendance/report", {"from": "2025-02-03", "to": "2025-02-09"}).status_code == 400


def test_the_report_needs_permission_and_stays_inside_the_company(acme, globex, plant_world):
    make_user(acme, "nobody", roles=())
    plant = str(plant_world["plant"].id)
    params = {"plant": plant, "from": "2025-01-06", "to": "2025-01-12"}
    assert logged_in_client(acme, "nobody").get(f"{API}/attendance/report", params).status_code == 403
    make_user(globex)
    assert logged_in_client(globex).get(f"{API}/attendance/report", params).status_code == 404
