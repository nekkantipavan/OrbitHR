import os
import shutil
import socket
import subprocess
import time
from datetime import date, datetime
from datetime import time as clock
from zoneinfo import ZoneInfo

import pytest
import redis
from django.core.management import call_command

from apps.attendance.consumer import DEAD_SUFFIX, GROUP
from apps.attendance.models import AttendanceDay, Badge, Device, Punch
from apps.org.models import Plant
from apps.people.models import Employment, Person
from apps.shifts.models import Shift
from common.tenancy import tenant_context

from .conftest import make_org

pytestmark = pytest.mark.django_db

IST = ZoneInfo("Asia/Kolkata")
STREAM = "punches-test"


@pytest.fixture(scope="module")
def redis_url():
    """A real Redis: REDIS_URL if the environment gives one, else a throwaway server on a free port."""
    if os.environ.get("TEST_REDIS_URL"):
        yield os.environ["TEST_REDIS_URL"]
        return
    binary = shutil.which("redis-server")
    if binary is None:
        pytest.skip("redis-server is not installed")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen(
        [binary, "--port", str(port), "--save", "", "--appendonly", "no"], stdout=subprocess.DEVNULL
    )
    url = f"redis://127.0.0.1:{port}/0"
    for _ in range(50):
        try:
            redis.Redis.from_url(url).ping()
            break
        except redis.ConnectionError:
            time.sleep(0.1)
    yield url
    proc.terminate()
    proc.wait(5)


@pytest.fixture
def stream(redis_url, settings):
    settings.REDIS_URL = redis_url
    settings.PUNCH_STREAM = STREAM
    client = redis.Redis.from_url(redis_url, decode_responses=True)
    client.delete(STREAM, STREAM + DEAD_SUFFIX)
    yield client
    client.delete(STREAM, STREAM + DEAD_SUFFIX)


@pytest.fixture
def worker(acme):
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        gs = Shift.objects.create(code="GS", name="General", start_time=clock(9), end_time=clock(17))
        person = Person.objects.create(employee_code="E1", first_name="Asha")
        Employment.objects.create(
            person=person, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1), shift=gs
        )
        Badge.objects.create(person=person, badge_id="B-E1")
    return person


def entry(uid, when, tenant="acme", device="gate-1", badge="B-E1", method="rfid"):
    utc = when.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "id": uid, "tenant": tenant, "device": device, "badge": badge, "method": method,
        "punched_at": utc, "received_at": utc,
    }  # fmt: skip


def at(hh, mm=0):
    return datetime(2025, 1, 6, hh, mm, tzinfo=IST)


def consume():
    call_command("consume_punches", "--once")


def test_punches_on_the_stream_become_attendance(acme, worker, stream):
    stream.xadd(STREAM, entry("p1", at(9, 0)))
    stream.xadd(STREAM, entry("p2", at(17, 30)))
    consume()
    with tenant_context(acme.id):
        assert Punch.objects.count() == 2
        day = AttendanceDay.objects.get(person=worker, date=date(2025, 1, 6))
        assert (day.status, day.worked_minutes, day.overtime_minutes) == ("present", 510, 30)
    assert stream.xpending(STREAM, GROUP)["pending"] == 0  # everything was acknowledged


def test_a_punch_delivered_twice_counts_once(acme, worker, stream):
    stream.xadd(STREAM, entry("same", at(9, 0)))
    stream.xadd(STREAM, entry("same", at(9, 0)))  # a retry from the gateway
    consume()
    with tenant_context(acme.id):
        assert Punch.objects.count() == 1


def test_running_again_does_not_reprocess_old_entries(acme, worker, stream):
    stream.xadd(STREAM, entry("p1", at(9, 0)))
    consume()
    consume()
    with tenant_context(acme.id):
        assert Punch.objects.count() == 1


def test_the_company_comes_from_the_entry_so_another_companys_badge_does_not_match(acme, globex, worker, stream):
    stream.xadd(STREAM, entry("g1", at(9, 0), tenant="globex"))  # same badge text, different company
    consume()
    with tenant_context(globex.id):
        punch = Punch.objects.get()
        assert punch.person_id is None  # globex has nobody with that badge
    with tenant_context(acme.id):
        assert Punch.objects.count() == 0


def test_an_unknown_company_or_unreadable_entry_goes_to_the_dead_letter_stream(acme, worker, stream):
    stream.xadd(STREAM, entry("x1", at(9, 0), tenant="nosuch"))
    stream.xadd(STREAM, {**entry("x2", at(9, 0)), "punched_at": "not-a-time"})
    stream.xadd(STREAM, {"id": "x3"})  # missing fields
    stream.xadd(STREAM, entry("ok", at(9, 0)))
    consume()
    dead = stream.xrange(STREAM + DEAD_SUFFIX)
    assert len(dead) == 3
    assert all("reason" in fields for _, fields in dead)
    with tenant_context(acme.id):
        assert Punch.objects.count() == 1  # the good one still went through
    assert stream.xpending(STREAM, GROUP)["pending"] == 0


def test_a_database_failure_leaves_the_entry_unacknowledged_for_a_retry(acme, worker, stream, monkeypatch):
    from django.db import OperationalError

    from apps.attendance import consumer

    stream.xadd(STREAM, entry("p1", at(9, 0)))

    def broken(**kwargs):
        raise OperationalError("database is down")

    monkeypatch.setattr(consumer.services, "record_punch", broken)
    with pytest.raises(OperationalError):
        consume()
    assert stream.xpending(STREAM, GROUP)["pending"] == 1
    assert stream.xlen(STREAM + DEAD_SUFFIX) == 0  # a database outage is not the punch's fault

    monkeypatch.undo()
    call_command("consume_punches", "--once", "--retry-pending")
    with tenant_context(acme.id):
        assert Punch.objects.count() == 1
    assert stream.xpending(STREAM, GROUP)["pending"] == 0


def test_the_punching_device_is_remembered_as_seen(acme, worker, stream):
    with tenant_context(acme.id):
        Device.objects.create(code="gate-1", name="Main gate", plant=Plant.objects.get())
    stream.xadd(STREAM, entry("p1", at(9, 0)))
    consume()
    with tenant_context(acme.id):
        assert Device.objects.get(code="gate-1").last_seen_at is not None


def test_compute_attendance_fills_a_day_for_everyone(acme, worker):
    call_command("compute_attendance", "--date", "2025-01-06", "--company", "acme")
    with tenant_context(acme.id):
        assert AttendanceDay.objects.get(person=worker).status == "absent"
