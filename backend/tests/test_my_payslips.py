"""An employee sees their own payslips, once approved, and nobody else's."""

import pytest

from apps.accounts.models import User
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_payroll_api import API, PF, component, new_run, present_all_january, set_salary, world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_own_payslips_show_only_after_approval(acme, world):  # noqa: F811
    hr, boss = logged_in_client(acme), logged_in_client(acme, "boss")
    basic = component(hr).json()["id"]
    hr.post(f"{API}/statutory-rules", {"kind": "pf", "effective_from": "2020-01-01", "rules": PF}, format="json")
    set_salary(hr, world["person"], basic)
    with tenant_context(acme.id):
        present_all_january(world["person"])
    make_user(acme, "asha", roles=())
    make_user(acme, "other", roles=())
    with tenant_context(acme.id):
        User.objects.filter(username="asha").update(person_id=world["person"].id)
    asha = logged_in_client(acme, "asha")

    run_id = new_run(hr, world).json()["id"]
    hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json")
    assert asha.get(f"{API}/me/payslips").json() == []  # still a draft
    slip = hr.get(f"{API}/payroll-runs/{run_id}").json()["payslips"][0]["id"]
    assert asha.get(f"{API}/me/payslips/{slip}/pdf").status_code == 404

    assert boss.post(f"{API}/payroll-runs/{run_id}/approve").status_code == 200
    mine = asha.get(f"{API}/me/payslips").json()
    assert [(m["id"], m["net"], m["run"]["month"]) for m in mine] == [(slip, "10560.00", 1)]
    assert {line["code"] for line in mine[0]["lines"]} >= {"BASIC"}
    pdf = asha.get(f"{API}/me/payslips/{slip}/pdf")
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    other = logged_in_client(acme, "other")
    assert other.get(f"{API}/me/payslips").status_code == 404
    assert other.get(f"{API}/me/payslips/{slip}/pdf").status_code == 404
