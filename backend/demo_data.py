"""Fill a local demo company with pay, attendance, leave and the other records, so every screen has something.

    python manage.py create_tenant acme "Acme Industries" --admin admin --password <password>
    python manage.py seed_demo acme
    python demo_data.py <password>

Also adds the logins `boss` (second approver) and `committee` (POSH) with that password. For a new, local demo
database only: it refuses to run unless DJANGO_DEBUG=1. All names and figures are made up.
"""

import os
import sys
from datetime import timedelta

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ["DJANGO_ALLOWED_HOSTS"] = "testserver"  # the script calls the API in-process

import django

django.setup()

from django.conf import settings  # noqa: E402
from django.utils import timezone  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from apps.accounts import services as access  # noqa: E402
from apps.accounts.models import User  # noqa: E402
from apps.attendance.models import AttendanceDay  # noqa: E402
from apps.core.models import Tenant  # noqa: E402
from apps.org.models import Plant  # noqa: E402
from apps.people.models import Person, PersonBankAccount, PersonStatutory  # noqa: E402
from common.tenancy import tenant_context  # noqa: E402

if not settings.DEBUG:
    sys.exit("Demo data is for local use only: set DJANGO_DEBUG=1.")
if len(sys.argv) != 2:
    sys.exit("Give the password you used for create_tenant.")
PW = sys.argv[1]
t = Tenant.objects.get(code="acme")
with tenant_context(t.id):
    if Plant.objects.filter(code="HYD").first() is None:
        sys.exit("Run seed_demo acme first.")
    if User.objects.filter(username="boss").exists():
        sys.exit("Demo records are already there.")
with tenant_context(t.id):
    for name, roles in (("boss", ["hr_admin"]), ("committee", ["posh_committee", "viewer"])):
        u = User.objects.filter(username=name).first() or User.objects.create_user(t, name, PW)
        for r in roles:
            access.grant_role(u, r)


def login(name):
    c = APIClient()
    assert (
        c.post("/api/v1/auth/login", {"tenant": "acme", "username": name, "password": PW}, format="json").status_code
        == 200
    )
    return c


hr, boss, ic = login("admin"), login("boss"), login("committee")


def post(c, path, body=None):
    r = c.post(f"/api/v1/{path}", body or {}, format="json")
    if r.status_code >= 300:
        print("FAIL", path, r.status_code, r.content[:200])
        return {}
    return r.json() if r.content else {}


basic = post(
    hr, "pay-components", {"code": "BASIC", "name": "Basic", "kind": "earning", "pf_wage": True, "esi_wage": True}
)
hra = post(
    hr,
    "pay-components",
    {"code": "HRA", "name": "House rent allowance", "kind": "earning", "esi_wage": True, "sort_order": 110},
)


def rule(kind, rules, state=""):
    post(hr, "statutory-rules", {"kind": kind, "state": state, "effective_from": "2024-04-01", "rules": rules})


rule("pf", {"wage_ceiling": 15000, "employee_rate": "12", "employer_rate": "12", "eps_rate": "8.33"})
rule("esi", {"wage_threshold": 21000, "employee_rate": "0.75", "employer_rate": "3.25"})
rule("pt", {"slabs": [{"from": 0, "to": 15000, "amount": 0}, {"from": 15000, "to": None, "amount": 200}]}, "Telangana")
rule("lwf", {"months": [1, 6, 12], "employee_amount": 20, "employer_amount": 40}, "Telangana")
rule("bonus", {"rate": "8.33", "eligibility_wage": 21000, "calculation_ceiling": 7000, "min_days": 30})
rule("gratuity", {"days_per_year": 15, "month_days": 26, "min_years": 5, "cap": 2000000})
rule(
    "tds",
    {
        "slabs": [{"from": 0, "to": 400000, "rate": 0}, {"from": 400000, "to": None, "rate": 5}],
        "standard_deduction": 75000,
        "rebate_limit": 1200000,
        "cess_rate": 4,
    },
)

today = timezone.localdate()
last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
months = [(last_month - timedelta(days=1)).replace(day=1), last_month]
with tenant_context(t.id):
    plant = Plant.objects.get(code="HYD")
    staff = list(Person.objects.filter(employments__plant=plant).order_by("employee_code").distinct())
    for i, p in enumerate(Person.objects.order_by("employee_code")):
        PersonStatutory.objects.get_or_create(
            person=p, defaults={"uan": f"1000{i:08d}", "esi_number": f"31{i:08d}", "tenant_id": t.id}
        )
        PersonBankAccount.objects.get_or_create(
            person=p,
            is_primary=True,
            defaults={
                "holder_name": p.full_name,
                "bank_name": "HDFC Bank",
                "account_number": f"5010{i:010d}",
                "ifsc": "HDFC0001234",
                "tenant_id": t.id,
            },
        )
for i, p in enumerate(staff):
    post(
        hr,
        f"people/{p.id}/salary",
        {
            "valid_from": "2024-01-01",
            "lines": [
                {"component": basic["id"], "amount": str(11000 + 900 * i)},
                {"component": hra["id"], "amount": str(4000 + 200 * i)},
            ],
        },
    )
post(
    hr,
    f"people/{staff[0].id}/loans",
    {"amount": "12000", "instalment": "2000", "starts_on": str(months[0]), "note": "Festival advance"},
)
with tenant_context(t.id):
    for p in staff:
        for first in months:
            d = first
            while d.month == first.month:
                AttendanceDay.objects.get_or_create(
                    person=p, date=d, defaults={"status": "off" if d.weekday() == 6 else "present", "tenant_id": t.id}
                )
                d += timedelta(days=1)
for first in months:
    run = post(hr, "payroll-runs", {"year": first.year, "month": first.month, "plant": str(plant.id)})
    post(hr, f"payroll-runs/{run['id']}/generate", {"allow_unresolved": True})
    post(boss, f"payroll-runs/{run['id']}/approve")
leave = post(hr, "leave-types", {"code": "CL", "name": "Casual leave", "annual_days": 12})
post(
    hr,
    "leave-requests",
    {
        "person": str(staff[1].id),
        "leave_type": leave["id"],
        "start_date": str(today + timedelta(days=7)),
        "end_date": str(today + timedelta(days=8)),
    },
)
for i, (cat, amt, desc) in enumerate(
    [("Travel", "450", "Bus to the Pune plant"), ("Safety gear", "1800", "Replacement gloves for line 2")]
):
    post(
        hr,
        "expense-claims",
        {"person": str(staff[i].id), "spent_on": str(last_month), "category": cat, "amount": amt, "description": desc},
    )
opening = post(hr, "openings", {"plant": str(plant.id), "title": "Maintenance Technician", "positions": 2})
for n, s in (("Ravi Kumar", "interview"), ("Lakshmi Devi", "applied")):
    c = post(hr, "candidates", {"opening": opening["id"], "name": n, "phone": "9876543210"})
    hr.patch(f"/api/v1/candidates/{c['id']}", {"stage": s}, format="json")
ses = post(
    hr,
    "training-sessions",
    {
        "title": "Fire safety drill",
        "held_on": str(last_month),
        "hours": "2",
        "plant": str(plant.id),
        "trainer": "S. Rao",
    },
)
for p in staff[:3]:
    post(hr, "training-attendance", {"session": ses["id"], "person": str(p.id), "completed": True})
cyc = post(hr, "appraisal-cycles", {"name": "2025-26", "starts_on": "2025-04-01", "ends_on": "2026-03-31"})
for i, p in enumerate(staff[:3]):
    post(
        hr,
        "appraisal-reviews",
        {"cycle": cyc["id"], "person": str(p.id), "rating": 3 + i % 3, "comments": "Steady work."},
    )
post(
    hr,
    "letter-templates",
    {
        "name": "Experience letter",
        "body": "To whom it may concern,\n\nThis is to certify that {name} ({employee_code}) "
        "has worked as {designation} at {plant} since {joined_on}.",
    },
)
post(
    ic,
    "posh-complaints",
    {
        "received_on": str(last_month),
        "complainant": "Demo person A",
        "respondent": "Demo person B",
        "details": "Demo text only.",
    },
)
post(hr, f"people/{staff[-1].id}/exit", {"last_working_day": str(today + timedelta(days=30))})
print(f"Demo records added for {len(staff)} people at the Hyderabad plant.")
