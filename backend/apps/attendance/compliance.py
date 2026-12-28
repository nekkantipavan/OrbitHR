"""Working-time checks and the muster roll, read from the worked-out attendance days. Nothing is stored."""

from datetime import date, datetime, timedelta

from apps.rostering import services as roster

from . import services
from .models import AttendanceDay

WORKED = ("present", "half_day", "missing_punch")
MARKS = {
    "present": "P",
    "half_day": "H",
    "absent": "A",
    "off": "O",
    "leave": "L",
    "holiday": "HD",
    "missing_punch": "M",
}


def _people(plant, start: date, end: date) -> list:
    jobs = roster.jobs_between(start, end, plant_id=plant.id).select_related("person")
    return sorted({j.person_id: j.person for j in jobs}.values(), key=lambda p: p.employee_code)


def _days(people, start: date, end: date) -> dict:
    out: dict = {}
    for row in AttendanceDay.objects.filter(person__in=people, date__range=(start, end)).order_by("date"):
        out.setdefault(row.person_id, {})[row.date] = row
    return out


def findings(plant, start: date, end: date) -> list[dict]:
    """Every breach of a limit that touches `start` to `end`. Weeks run Monday to Sunday and are counted whole;
    overtime is counted over the calendar quarter that `end` falls in."""
    policy = services.get_policy()
    people = _people(plant, start, end)
    quarter = date(end.year, (end.month - 1) // 3 * 3 + 1, 1)
    first_week = start - timedelta(days=start.weekday())
    last_week = end + timedelta(days=6 - end.weekday())
    lookback = min(first_week, quarter, start - timedelta(days=policy.days_in_row))
    days = _days(people, lookback, last_week)
    found = []

    def add(person, rule, day, value, limit):
        found.append({"person": person, "rule": rule, "date": day, "value": value, "limit": limit})

    for person in people:
        rows = days.get(person.id, {})
        weeks: dict = {}
        overtime, run, previous = 0, 0, None
        for n in range((last_week - lookback).days + 1):
            day = lookback + timedelta(days=n)
            row = rows.get(day)
            worked = row is not None and row.status in WORKED
            run = run + 1 if worked else 0
            if row is None:
                previous = None
                continue
            monday = day - timedelta(days=day.weekday())
            if first_week <= monday <= last_week:
                weeks[monday] = weeks.get(monday, 0) + row.worked_minutes
            if quarter <= day <= end:
                overtime += row.overtime_minutes
            if start <= day <= end:
                if row.worked_minutes > policy.daily_hours * 60:
                    add(person, "day_hours", day, round(row.worked_minutes / 60, 1), float(policy.daily_hours))
                if run == policy.days_in_row + 1:
                    add(person, "no_rest_day", day, run, policy.days_in_row)
                if previous and previous.last_out and row.first_in:
                    rest = (row.first_in - previous.last_out).total_seconds() / 3600
                    if 0 <= rest < policy.rest_hours:
                        add(person, "rest_between", day, round(rest, 1), policy.rest_hours)
            previous = row
        for monday, minutes in weeks.items():
            if minutes > policy.weekly_hours * 60:
                add(person, "week_hours", monday, round(minutes / 60, 1), policy.weekly_hours)
        if overtime > policy.quarter_overtime_hours * 60:
            add(person, "quarter_overtime", quarter, round(overtime / 60, 1), policy.quarter_overtime_hours)
    return sorted(found, key=lambda f: (f["person"].employee_code, f["date"], f["rule"]))


def muster(plant, month_start: date) -> tuple[int, list[dict]]:
    """One row per person with a mark for each day of the month. A day not worked out is left blank."""
    end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    people = _people(plant, month_start, end)
    days = _days(people, month_start, end)
    rows = []
    for person in people:
        mine = days.get(person.id, {})
        marks = [
            MARKS.get(getattr(mine.get(month_start + timedelta(days=n)), "status", ""), "") for n in range(end.day)
        ]
        rows.append(
            {
                "person": person,
                "marks": marks,
                "present": marks.count("P") + marks.count("H") * 0.5,
                "absent": marks.count("A"),
                "leave": marks.count("L"),
                "overtime_minutes": sum(r.overtime_minutes for r in mine.values()),
            }
        )
    return end.day, rows


def _span(day: date, shift):
    """(start, end) of a planned shift on `day`, or None when it has no times."""
    if shift is None or shift.start_time is None or shift.end_time is None:
        return None
    start = datetime.combine(day, shift.start_time)
    end = datetime.combine(day + timedelta(days=1 if shift.ends_next_day else 0), shift.end_time)
    return start, end


def planned_rest_warnings(plant, week_start: date, required_hours: int) -> list:
    """Days in the week where the roster leaves less than `required_hours` between one shift's end and the next
    day's start. Looks at the Sunday before the week too. Days off and shifts without times are skipped."""
    previous = roster.weekly_roster(plant.id, week_start - timedelta(days=7))
    current = roster.weekly_roster(plant.id, week_start)
    last_sunday = {r["person"].id: r["days"][-1] for r in previous["rows"]}
    warnings = []
    for row in current["rows"]:
        cells = ([last_sunday[row["person"].id]] if row["person"].id in last_sunday else []) + row["days"]
        for before, after in zip(cells, cells[1:], strict=False):
            if after["date"] < week_start or after["date"] != before["date"] + timedelta(days=1):
                continue
            a, b = _span(before["date"], before["shift"]), _span(after["date"], after["shift"])
            if a is None or b is None:
                continue
            rest = (b[0] - a[1]).total_seconds() / 3600
            if rest < required_hours:
                warnings.append({"person": row["person"], "date": after["date"], "rest_hours": round(rest, 1)})
    return sorted(warnings, key=lambda w: (w["date"], w["person"].employee_code))
