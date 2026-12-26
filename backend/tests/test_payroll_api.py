from datetime import date

import pytest

from apps.attendance.models import AttendanceDay
from apps.core.models import AuditLog
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"
PF = {"wage_ceiling": 15000, "employee_rate": "12", "employer_rate": "12", "eps_rate": "8.33"}


@pytest.fixture
def world(acme):
    make_user(acme)  # 'hr', an administrator
    make_user(acme, "boss")
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        person = Person.objects.create(employee_code="E1", first_name="Asha")
        Employment.objects.create(
            person=person, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1)
        )
    return {"plant": plant, "person": person}


def present_all_january(person):
    for n in range(1, 32):
        AttendanceDay.objects.create(person=person, date=date(2025, 1, n), status="present")


def set_salary(client, person, basic, amount="12000", valid_from="2024-01-01", **extra):
    body = {"valid_from": valid_from, "lines": [{"component": basic, "amount": amount}], **extra}
    return client.post(f"{API}/people/{person.id}/salary", body, format="json")


def new_run(client, w):
    body = {"year": 2025, "month": 1, "plant": str(w["plant"].id)}
    return client.post(f"{API}/payroll-runs", body, format="json")


def component(client, code="BASIC", **over):
    body = {"code": code, "name": code.title(), "kind": "earning", "pf_wage": True, **over}
    return client.post(f"{API}/pay-components", body, format="json")


def test_only_people_with_payroll_permissions_can_see_pay(acme, world):
    make_user(acme, "view", roles=("viewer",))
    make_user(acme, "nobody", roles=())
    for name in ("view", "nobody"):
        client = logged_in_client(acme, name)
        assert client.get(f"{API}/pay-components").status_code == 403
        assert client.get(f"{API}/payroll-runs").status_code == 403
        assert client.get(f"{API}/people/{world['person'].id}/salary").status_code == 403


def test_pay_components_are_company_data(acme, world):
    client = logged_in_client(acme)
    created = component(client)
    assert created.status_code == 201 and created.json()["code"] == "BASIC"
    assert component(client).status_code == 400  # same code twice
    assert component(client, "CANTEEN", kind="deduction").status_code == 400  # a deduction cannot be PF wage
    ok = component(client, "CANTEEN", kind="deduction", pf_wage=False, prorate=False)
    assert ok.status_code == 201
    cid = created.json()["id"]
    assert client.patch(f"{API}/pay-components/{cid}", {"code": "OTHER"}, format="json").status_code == 400
    assert client.patch(f"{API}/pay-components/{cid}", {"kind": "deduction"}, format="json").status_code == 400
    assert client.patch(f"{API}/pay-components/{cid}", {"is_active": False}, format="json").json()["is_active"] is False
    assert [c["code"] for c in client.get(f"{API}/pay-components").json()] == ["BASIC", "CANTEEN"]


def test_statutory_rules_are_validated_and_listed(acme, world):
    client = logged_in_client(acme)
    good = {"kind": "pf", "effective_from": "2025-01-01", "rules": PF}
    assert client.post(f"{API}/statutory-rules", good, format="json").status_code == 201
    assert client.post(f"{API}/statutory-rules", good, format="json").status_code == 400  # same version again
    bad_day = {**good, "effective_from": "2025-03-15"}
    assert client.post(f"{API}/statutory-rules", bad_day, format="json").status_code == 400
    assert client.post(f"{API}/statutory-rules", {**good, "kind": "bogus"}, format="json").status_code == 400
    slabs = [{"from": 0, "to": 15000, "amount": 0}, {"from": 15000, "to": None, "amount": 200}]
    pt = {"kind": "pt", "state": "Telangana", "effective_from": "2025-01-01", "rules": {"slabs": slabs}}
    assert client.post(f"{API}/statutory-rules", pt, format="json").status_code == 201
    holes = [{"from": 0, "to": 10000, "amount": 0}, {"from": 12000, "to": None, "amount": 200}]
    gap = {**pt, "state": "Karnataka", "rules": {"slabs": holes}}
    assert client.post(f"{API}/statutory-rules", gap, format="json").status_code == 400
    assert len(client.get(f"{API}/statutory-rules").json()) == 2
    assert [r["kind"] for r in client.get(f"{API}/statutory-rules?kind=pt").json()] == ["pt"]


def test_setting_a_salary_and_revising_it(acme, world):
    client = logged_in_client(acme)
    basic = component(client).json()["id"]
    url = f"{API}/people/{world['person'].id}/salary"
    first = set_salary(client, world["person"], basic)
    assert first.status_code == 201
    assert first.json()["monthly_gross"] == "12000.00"
    second = set_salary(client, world["person"], basic, "13000", "2024-07-01", pf_applicable=False)
    assert second.status_code == 201
    history = client.get(url).json()
    assert [h["valid_from"] for h in history] == ["2024-07-01", "2024-01-01"]
    assert history[1]["valid_to"] == "2024-07-01" and history[0]["pf_applicable"] is False
    assert set_salary(client, world["person"], basic, "1", "2024-03-01").status_code == 400
    assert client.post(url, {"valid_from": "2025-01-01", "lines": []}, format="json").status_code == 400
    with tenant_context(acme.id):
        entry = AuditLog.objects.get(action="payroll.salary.assign", changes__valid_from="2024-01-01")
        assert "12000" not in str(entry.changes)


def test_a_run_from_creation_to_approval_by_a_second_person(acme, world):
    hr, boss = logged_in_client(acme), logged_in_client(acme, "boss")
    basic = component(hr).json()["id"]
    hr.post(f"{API}/statutory-rules", {"kind": "pf", "effective_from": "2020-01-01", "rules": PF}, format="json")
    set_salary(hr, world["person"], basic)
    with tenant_context(acme.id):
        present_all_january(world["person"])

    made = new_run(hr, world)
    assert made.status_code == 201
    run_id = made.json()["id"]
    assert new_run(hr, world).status_code == 400
    assert hr.post(f"{API}/payroll-runs/{run_id}/approve").status_code == 400  # nothing built yet

    built = hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json")
    assert built.status_code == 200
    assert built.json()["summary"]["payslips"] == 1 and built.json()["summary"]["missing_rules"] == ["esi", "pt"]

    detail = hr.get(f"{API}/payroll-runs/{run_id}").json()
    row = detail["payslips"][0]
    assert (row["gross"], row["deductions"], row["net"]) == ("12000.00", "1440.00", "10560.00")
    slip = hr.get(f"{API}/payslips/{row['id']}").json()
    lines = [(x["code"], x["amount"]) for x in slip["lines"]]
    assert lines == [("BASIC", "12000.00"), ("PF_EE", "1440.00"), ("PF_ER", "1440.00")]
    assert slip["snapshot"]["rules"]["pf"] == "2020-01-01"

    assert hr.post(f"{API}/payroll-runs/{run_id}/approve").status_code == 403  # the preparer cannot approve
    done = boss.post(f"{API}/payroll-runs/{run_id}/approve")
    assert done.status_code == 200 and done.json()["status"] == "approved"
    assert hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json").status_code == 400
    assert boss.post(f"{API}/payroll-runs/{run_id}/approve").status_code == 400
    with tenant_context(acme.id):
        actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"payroll.run.create", "payroll.run.generate", "payroll.run.approve"} <= actions


def test_unsettled_days_are_explained_and_can_be_accepted(acme, world):
    hr = logged_in_client(acme)
    basic = component(hr).json()["id"]
    set_salary(hr, world["person"], basic)
    run_id = hr.post(
        f"{API}/payroll-runs", {"year": 2025, "month": 1, "plant": str(world["plant"].id)}, format="json"
    ).json()["id"]
    refused = hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json")
    assert refused.status_code == 400 and "E1" in refused.json()["detail"]
    accepted = hr.post(f"{API}/payroll-runs/{run_id}/generate", {"allow_unresolved": True}, format="json")
    assert accepted.status_code == 200 and accepted.json()["summary"]["unresolved"] == 1
    assert hr.get(f"{API}/payroll-runs/{run_id}").json()["payslips"][0]["paid_days"] == "0.0"


def test_runs_and_payslips_of_another_company_are_invisible(acme, globex, world):
    make_user(globex, "other")
    hr = logged_in_client(acme)
    run_id = hr.post(
        f"{API}/payroll-runs", {"year": 2025, "month": 1, "plant": str(world["plant"].id)}, format="json"
    ).json()["id"]
    other = logged_in_client(globex, "other")
    assert other.get(f"{API}/payroll-runs").json() == []
    assert other.get(f"{API}/payroll-runs/{run_id}").status_code == 404


def test_preparing_payroll_and_approving_it_are_separate_permissions(acme, world):
    from apps.accounts import services as access
    from apps.accounts.models import Role

    make_user(acme, "prep", roles=())
    with tenant_context(acme.id):
        role = Role.objects.create(code="payroll-preparer", name="Payroll preparer")
        access.set_role_permissions(role, ["payroll.view", "payroll.manage"])
        from apps.accounts.models import User

        access.grant_role(User.objects.get(username="prep"), "payroll-preparer")
    hr, prep = logged_in_client(acme), logged_in_client(acme, "prep")
    run_id = new_run(prep, world).json()["id"]  # may prepare
    basic = component(hr).json()["id"]
    set_salary(hr, world["person"], basic)
    with tenant_context(acme.id):
        present_all_january(world["person"])
    assert prep.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json").status_code == 200
    assert prep.post(f"{API}/payroll-runs/{run_id}/approve").status_code == 403  # may not approve
    make_user(acme, "looker", roles=())
    with tenant_context(acme.id):
        from apps.accounts.models import User

        lookers = Role.objects.create(code="payroll-looker", name="Payroll looker")
        access.set_role_permissions(lookers, ["payroll.view"])
        access.grant_role(User.objects.get(username="looker"), "payroll-looker")
    looker = logged_in_client(acme, "looker")
    assert looker.get(f"{API}/payroll-runs/{run_id}").status_code == 200
    assert looker.post(f"{API}/payroll-runs/{run_id}/approve").status_code == 403  # someone else, but view only
    assert looker.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json").status_code == 403
    assert hr.post(f"{API}/payroll-runs/{run_id}/approve").status_code == 200  # hr did not prepare it
    assert prep.post(f"{API}/people/{world['person'].id}/salary", {}, format="json").status_code == 400  # may manage


def approved_run(acme, world):
    hr, boss = logged_in_client(acme), logged_in_client(acme, "boss")
    basic = component(hr).json()["id"]
    hr.post(f"{API}/statutory-rules", {"kind": "pf", "effective_from": "2020-01-01", "rules": PF}, format="json")
    set_salary(hr, world["person"], basic)
    with tenant_context(acme.id):
        present_all_january(world["person"])
    run_id = new_run(hr, world).json()["id"]
    hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json")
    slip_id = hr.get(f"{API}/payroll-runs/{run_id}").json()["payslips"][0]["id"]
    return hr, boss, run_id, slip_id


def test_payslip_pdf_only_after_approval_and_only_with_permission(acme, world):
    hr, boss, run_id, slip_id = approved_run(acme, world)
    assert hr.get(f"{API}/payslips/{slip_id}/pdf").status_code == 400  # still a draft
    assert hr.get(f"{API}/payroll-runs/{run_id}/payslips.pdf").status_code == 400
    boss.post(f"{API}/payroll-runs/{run_id}/approve")

    one = hr.get(f"{API}/payslips/{slip_id}/pdf")
    assert one.status_code == 200 and one["Content-Type"] == "application/pdf"
    assert one.content.startswith(b"%PDF")
    assert "payslip-E1-2025-01.pdf" in one["Content-Disposition"]
    allp = hr.get(f"{API}/payroll-runs/{run_id}/payslips.pdf")
    assert allp.status_code == 200 and allp.content.startswith(b"%PDF")
    assert "payslips-2025-01" in allp["Content-Disposition"]

    make_user(acme, "view", roles=("viewer",))
    assert logged_in_client(acme, "view").get(f"{API}/payslips/{slip_id}/pdf").status_code == 403


def test_bank_advice_lists_who_is_paid_where_and_who_is_skipped(acme, world):
    from apps.people.models import PersonBankAccount

    hr, boss, run_id, _ = approved_run(acme, world)
    assert hr.get(f"{API}/payroll-runs/{run_id}/bank-advice").status_code == 400  # not approved yet
    boss.post(f"{API}/payroll-runs/{run_id}/approve")

    preview = hr.get(f"{API}/payroll-runs/{run_id}/bank-advice").json()
    assert preview["count"] == 0 and preview["skipped"] == [
        {"employee_code": "E1", "reason": "No bank account on file"}
    ]

    with tenant_context(acme.id):
        PersonBankAccount.objects.create(
            person=world["person"], holder_name="Asha Rao", bank_name="Test Bank",
            account_number="123456789012", ifsc="TEST0001234", is_primary=True,
        )  # fmt: skip
    preview = hr.get(f"{API}/payroll-runs/{run_id}/bank-advice").json()
    assert (preview["count"], preview["total"], preview["skipped"]) == (1, "10560.00", [])
    assert "123456789012" not in str(preview)  # the preview never shows the full number

    csv = hr.get(f"{API}/payroll-runs/{run_id}/bank-advice.csv")
    assert csv.status_code == 200 and csv["Content-Type"].startswith("text/csv")
    lines = csv.content.decode().splitlines()
    assert lines[0] == "Sr,Employee code,Beneficiary name,Account number,IFSC,Bank,Amount,Narration"
    assert lines[1] == "1,E1,Asha Rao,123456789012,TEST0001234,Test Bank,10560.00,Salary January 2025"
    assert len(lines) == 2
    with tenant_context(acme.id):
        entry = AuditLog.objects.get(action="payroll.bank_advice.download")
        assert "123456789012" not in str(entry.changes)


def test_bank_advice_needs_permission_to_see_account_numbers(acme, world):
    from apps.accounts.models import Role, RolePermission, UserRole

    hr, boss, run_id, _ = approved_run(acme, world)
    boss.post(f"{API}/payroll-runs/{run_id}/approve")
    user = make_user(acme, "payonly", roles=())
    with tenant_context(acme.id):
        role = Role.objects.create(code="payview", name="Payroll viewer")
        RolePermission.objects.create(role=role, permission="payroll.view")
        UserRole.objects.create(user=user, role=role)
    client = logged_in_client(acme, "payonly")
    assert client.get(f"{API}/payroll-runs/{run_id}").status_code == 200  # may see the run
    assert client.get(f"{API}/payroll-runs/{run_id}/bank-advice").status_code == 403
    assert client.get(f"{API}/payroll-runs/{run_id}/bank-advice.csv").status_code == 403


ESI_RULE = {"wage_threshold": 21000, "employee_rate": "0.75", "employer_rate": "3.25"}


def test_pf_and_esi_return_files_for_an_approved_run(acme, world):
    from apps.people.models import PersonStatutory

    hr, boss, run_id, _ = approved_run(acme, world)
    hr.post(f"{API}/statutory-rules", {"kind": "esi", "effective_from": "2020-01-01", "rules": ESI_RULE}, format="json")
    basic_id = hr.get(f"{API}/pay-components").json()[0]["id"]
    hr.patch(f"{API}/pay-components/{basic_id}", {"esi_wage": True}, format="json")
    hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json")  # rebuild with the ESI rule
    assert hr.get(f"{API}/payroll-runs/{run_id}/pf-ecr.txt").status_code == 400  # not approved
    boss.post(f"{API}/payroll-runs/{run_id}/approve")

    preview = hr.get(f"{API}/payroll-runs/{run_id}/return-files").json()
    expected = [{"employee_code": "E1", "reason": "No UAN on file"}]
    assert preview["pf"] == {"count": 0, "skipped": expected}
    assert preview["esi"]["skipped"] == [{"employee_code": "E1", "reason": "No ESI number on file"}]

    with tenant_context(acme.id):
        PersonStatutory.objects.create(person=world["person"], uan="100200300400", esi_number="5000123456")
    preview = hr.get(f"{API}/payroll-runs/{run_id}/return-files").json()
    assert preview["pf"] == {"count": 1, "skipped": []} and preview["esi"] == {"count": 1, "skipped": []}
    assert "100200300400" not in str(preview)

    ecr = hr.get(f"{API}/payroll-runs/{run_id}/pf-ecr.txt")
    assert ecr.status_code == 200 and ecr["Content-Type"].startswith("text/plain")
    # UAN, name, gross, EPF wage, EPS wage, EDLI wage, EPF EE, EPS ER, EPF-EPS difference ER, days not worked, refund
    assert ecr.content.decode().splitlines() == [
        "100200300400#~#Asha#~#12000#~#12000#~#12000#~#12000#~#1440#~#1000#~#440#~#0#~#0"
    ]

    esi = hr.get(f"{API}/payroll-runs/{run_id}/esi-return.csv")
    rows = esi.content.decode().splitlines()
    assert rows[0] == "IP number,IP name,Days worked,Total monthly wages,Reason for zero days,Last working day"
    assert rows[1] == "5000123456,Asha,31,12000,,"
    with tenant_context(acme.id):
        assert AuditLog.objects.filter(action="payroll.return_file.download").count() == 2


def test_pension_wage_has_its_own_ceiling_when_the_company_enters_one(acme, world):
    hr = logged_in_client(acme)
    basic = component(hr).json()["id"]
    rules = {**PF, "wage_ceiling": 50000, "eps_wage_ceiling": 15000, "edli_wage_ceiling": 15000}
    body = {"kind": "pf", "effective_from": "2020-01-01", "rules": rules}
    assert hr.post(f"{API}/statutory-rules", body, format="json").status_code == 201
    set_salary(hr, world["person"], basic, "30000")
    with tenant_context(acme.id):
        present_all_january(world["person"])
    run_id = new_run(hr, world).json()["id"]
    hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json")
    slip_id = hr.get(f"{API}/payroll-runs/{run_id}").json()["payslips"][0]["id"]
    pf = hr.get(f"{API}/payslips/{slip_id}").json()["snapshot"]["pf"]
    assert (pf["wage"], pf["eps_wage"], pf["edli_wage"]) == ("30000", "15000", "15000")
    assert (pf["employer"], pf["pension_part"], pf["provident_part"]) == ("3600", "1250", "2350")


def test_labour_welfare_fund_is_taken_only_in_the_months_the_state_rule_names(acme, world):
    hr = logged_in_client(acme)
    basic = component(hr).json()["id"]
    body = {"kind": "lwf", "state": "Telangana", "effective_from": "2020-01-01"}
    rules = {"months": [1, 12], "employee_amount": "20", "employer_amount": "40"}
    assert hr.post(f"{API}/statutory-rules", {**body, "rules": rules}, format="json").status_code == 201
    for bad in ({**rules, "months": []}, {**rules, "months": [13]}, {"months": [1]}):
        later = {**body, "effective_from": "2024-01-01", "rules": bad}
        assert hr.post(f"{API}/statutory-rules", later, format="json").status_code == 400, bad
    assert hr.post(f"{API}/statutory-rules", {**body, "state": "", "rules": rules}, format="json").status_code == 400
    set_salary(hr, world["person"], basic)
    with tenant_context(acme.id):
        present_all_january(world["person"])
    run_id = new_run(hr, world).json()["id"]
    hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json")
    row = hr.get(f"{API}/payroll-runs/{run_id}").json()["payslips"][0]
    assert (row["deductions"], row["net"], row["employer_cost"]) == ("20.00", "11980.00", "40.00")

    # February is not one of the rule's months
    body = {"year": 2025, "month": 2, "plant": str(world["plant"].id)}
    february = hr.post(f"{API}/payroll-runs", body, format="json").json()["id"]
    hr.post(f"{API}/payroll-runs/{february}/generate", {"allow_unresolved": True}, format="json")
    assert hr.get(f"{API}/payroll-runs/{february}").json()["payslips"][0]["employer_cost"] == "0.00"


def test_labour_welfare_fund_skips_wages_above_the_rules_ceiling(acme, world):
    hr = logged_in_client(acme)
    basic = component(hr).json()["id"]
    rules = {"months": [1], "employee_amount": "20", "employer_amount": "40", "wage_ceiling": 10000}
    body = {"kind": "lwf", "state": "Telangana", "effective_from": "2020-01-01", "rules": rules}
    assert hr.post(f"{API}/statutory-rules", body, format="json").status_code == 201
    set_salary(hr, world["person"], basic)
    with tenant_context(acme.id):
        present_all_january(world["person"])
    run_id = new_run(hr, world).json()["id"]
    hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json")
    assert hr.get(f"{API}/payroll-runs/{run_id}").json()["payslips"][0]["employer_cost"] == "0.00"
