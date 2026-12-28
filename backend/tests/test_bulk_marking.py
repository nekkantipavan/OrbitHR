"""Marking a whole shift present in one go. It raises corrections; someone else still approves them."""

import pytest

from apps.attendance.models import AttendanceDay
from apps.core.models import AuditLog  # noqa: E402
from common.tenancy import tenant_context  # noqa: E402

from .conftest import logged_in_client, make_user
from .test_attendance_api import API, MON, plant_world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_bulk_marking_raises_pending_corrections_and_skips_the_rest(acme, plant_world):  # noqa: F811
    hr = logged_in_client(acme)
    a, b = plant_world["people"]
    body = {
        "date": MON.isoformat(),
        "people": [str(a.id), str(b.id)],
        "in_time": "09:00",
        "out_time": "17:00",
        "reason": "Device down",
    }
    first = hr.post(f"{API}/regularisations/bulk", body, format="json")
    assert first.status_code == 201 and first.json()["created"] == 2 and first.json()["skipped"] == []

    again = hr.post(f"{API}/regularisations/bulk", body, format="json").json()
    assert again["created"] == 0 and {s["reason"] for s in again["skipped"]} == {"Already waiting for a decision."}

    pending = hr.get(f"{API}/regularisations?status=pending").json()
    assert len(pending) == 2
    with tenant_context(acme.id):
        assert not AttendanceDay.objects.filter(person=a, date=MON, status="present").exists()  # nothing counted yet
        assert AuditLog.objects.filter(action="attendance.regularisation.bulk").count() == 1

    make_user(acme, "boss")
    boss = logged_in_client(acme, "boss")
    assert (
        hr.post(f"{API}/regularisations/{pending[0]['id']}/decide", {"decision": "approve"}, format="json").status_code
        == 403
    )
    assert (
        boss.post(
            f"{API}/regularisations/{pending[0]['id']}/decide", {"decision": "approve"}, format="json"
        ).status_code
        == 200
    )


def test_bulk_marking_checks_the_input(acme, plant_world):  # noqa: F811
    hr = logged_in_client(acme)
    ids = [str(p.id) for p in plant_world["people"]]
    ok = {"date": MON.isoformat(), "people": ids, "in_time": "09:00", "out_time": "17:00", "reason": "x"}
    assert hr.post(f"{API}/regularisations/bulk", {**ok, "people": []}, format="json").status_code == 400
    assert hr.post(f"{API}/regularisations/bulk", {**ok, "in_time": "9am"}, format="json").status_code == 400
    assert hr.post(f"{API}/regularisations/bulk", {**ok, "reason": ""}, format="json").status_code == 400
    night = hr.post(f"{API}/regularisations/bulk", {**ok, "in_time": "22:00", "out_time": "06:00"}, format="json")
    assert night.status_code == 201 and night.json()["created"] == 2  # an overnight shift ends the next morning
    plain = make_user(acme, "plain", roles=())
    assert logged_in_client(acme, "plain").post(f"{API}/regularisations/bulk", ok, format="json").status_code == 403
    assert plain
