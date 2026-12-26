"""Reads punches the gateway put on a Redis stream and stores them.

The gateway promises "at least once", so the same punch can arrive twice; `record_punch` ignores repeats.
An entry that can never succeed (unknown company, unreadable time, missing field) is moved to a dead-letter
stream with the reason, and acknowledged so it does not block the rest. A failure that may be temporary, such
as the database being down, is NOT acknowledged: the entry stays pending and is retried.
"""

import socket
from datetime import UTC, datetime

import redis
from django.conf import settings

from apps.core.models import Tenant
from common.tenancy import tenant_context

from . import services

GROUP = "attendance"
DEAD_SUFFIX = ":dead"
REQUIRED = ("id", "tenant", "device", "badge", "method", "punched_at", "received_at")
BATCH = 100


class BadEntry(Exception):
    """The entry itself is wrong; trying again will not help."""


def client() -> redis.Redis:
    return redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)


def _moment(value: str) -> datetime:
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as exc:
        raise BadEntry(f"unreadable time {value!r}") from exc
    if moment.tzinfo is None:
        raise BadEntry(f"time without a zone {value!r}")
    return moment.astimezone(UTC)


def handle(fields: dict) -> None:
    missing = [name for name in REQUIRED if not fields.get(name)]
    if missing:
        raise BadEntry("missing " + ", ".join(missing))
    limits = {"id": 64, "device": 40, "badge": 40, "method": 12}
    for name, limit in limits.items():
        if len(fields[name]) > limit:
            raise BadEntry(f"{name} is longer than {limit} characters")
    punched_at, received_at = _moment(fields["punched_at"]), _moment(fields["received_at"])
    tenant = Tenant.objects.filter(code=fields["tenant"]).first()
    if tenant is None:
        raise BadEntry(f"unknown company {fields['tenant']!r}")
    with tenant_context(tenant.id):
        services.record_punch(
            uid=fields["id"],
            device_code=fields["device"],
            badge_id=fields["badge"],
            method=fields["method"],
            punched_at=punched_at,
            received_at=received_at,
        )


def _process(conn: redis.Redis, stream: str, entries) -> int:
    done = 0
    for entry_id, fields in entries:
        if fields is None:  # trimmed from the stream while pending
            conn.xack(stream, GROUP, entry_id)
            continue
        try:
            handle(fields)
        except BadEntry as exc:
            conn.xadd(stream + DEAD_SUFFIX, {**fields, "reason": str(exc), "source_id": entry_id}, maxlen=10000)
        conn.xack(stream, GROUP, entry_id)  # reached only if stored or dead-lettered; other errors propagate
        done += 1
    return done


def run(*, once: bool = False, retry_pending: bool = False, consumer: str | None = None, block_ms: int = 5000) -> int:
    """Consumes the stream. With once=True it stops when nothing new is waiting. Returns entries handled."""
    conn = client()
    stream = settings.PUNCH_STREAM
    consumer = consumer or socket.gethostname()
    try:
        conn.xgroup_create(stream, GROUP, id="0", mkstream=True)
    except redis.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise
    handled = 0
    if retry_pending or not once:  # pick up what an earlier run read but did not finish
        while True:
            reply = conn.xreadgroup(GROUP, consumer, {stream: "0"}, count=BATCH)
            entries = reply[0][1] if reply else []
            if not entries:
                break
            handled += _process(conn, stream, entries)
        _claim_stale(conn, stream, consumer)
    while True:
        reply = conn.xreadgroup(GROUP, consumer, {stream: ">"}, count=BATCH, block=None if once else block_ms)
        entries = reply[0][1] if reply else []
        if entries:
            handled += _process(conn, stream, entries)
        elif once:
            return handled


def _claim_stale(conn: redis.Redis, stream: str, consumer: str, idle_ms: int = 60000) -> None:
    """Take over entries another (crashed) worker read more than a minute ago and never acknowledged."""
    start = "0-0"
    while True:
        start, claimed, _ = conn.xautoclaim(stream, GROUP, consumer, min_idle_time=idle_ms, start_id=start, count=BATCH)
        _process(conn, stream, claimed)
        if start == "0-0":
            return
