import csv
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByAction, PermissionByMethod
from apps.accounts.scope import in_plants, require_company_wide, require_plant
from apps.accounts.services import permissions_for
from apps.core import audit
from apps.org.models import Plant
from apps.people.models import Person
from apps.people.selectors import get_visible_person

from . import pdf, reports, services
from .models import (
    Loan,
    PayComponent,
    PayrollRun,
    Payslip,
    SalaryAssignment,
    SalaryStructure,
    SalaryStructureLine,
    StatutoryRule,
    TaxDeclaration,
)
from .serializers import (
    LoanInput,
    PayComponentSerializer,
    RunInput,
    SalaryInput,
    StatutoryRuleSerializer,
    loan_json,
    payslip_json,
    payslip_row,
    rule_json,
    run_json,
    salary_json,
)


class RuleBroken(APIException):
    status_code = 400
    default_detail = "This breaks a payroll rule."


def _rules(call, *args, **kwargs):
    try:
        return call(*args, **kwargs)
    except services.PayrollForbidden as exc:
        raise PermissionDenied(str(exc)) from exc
    except services.PayrollRuleError as exc:
        raise RuleBroken(str(exc)) from exc


def _audit(request, action, object_type, obj_id, changes):
    audit.record(actor=request.user, action=action, object_type=object_type, object_id=obj_id, changes=changes)


class PayComponentViewSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    serializer_class = PayComponentSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = {"list": "payroll.view", "create": "payroll.manage", "partial_update": "payroll.manage"}
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return PayComponent.objects.order_by("sort_order", "code")

    @transaction.atomic
    def perform_create(self, serializer):
        require_company_wide(self.request.user)
        obj = serializer.save()
        _audit(self.request, "payroll.component.create", "payroll.paycomponent", obj.id, {"code": obj.code})

    @transaction.atomic
    def perform_update(self, serializer):
        require_company_wide(self.request.user)
        old = serializer.instance
        changed = sorted(f for f, v in serializer.validated_data.items() if getattr(old, f) != v)
        obj = serializer.save()
        if changed:
            _audit(
                self.request,
                "payroll.component.update",
                "payroll.paycomponent",
                obj.id,
                {"code": obj.code, "fields": changed},
            )


class RuleList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view", "POST": "payroll.manage"}

    def get(self, request):
        rows = StatutoryRule.objects.all()
        kind = request.query_params.get("kind")
        if kind in StatutoryRule.Kind.values:
            rows = rows.filter(kind=kind)
        return Response([rule_json(r) for r in rows])

    @transaction.atomic
    def post(self, request):
        require_company_wide(request.user)
        data = StatutoryRuleSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        rule = _rules(services.add_rule, **data.validated_data)
        _audit(
            request,
            "payroll.rule.create",
            "payroll.statutoryrule",
            rule.id,
            {"kind": rule.kind, "state": rule.state, "effective_from": rule.effective_from.isoformat()},
        )
        return Response(rule_json(rule), status=status.HTTP_201_CREATED)


class Salary(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view", "POST": "payroll.manage"}

    def get(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        rows = SalaryAssignment.objects.filter(person=person).prefetch_related("lines__component")
        return Response([salary_json(a) for a in rows])

    @transaction.atomic
    def post(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        data = SalaryInput(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        assignment = _rules(
            services.assign_salary,
            person=person,
            valid_from=v["valid_from"],
            lines=[(x["component"], x["amount"]) for x in v["lines"]],
            pf_applicable=v["pf_applicable"],
            esi_applicable=v["esi_applicable"],
            pt_applicable=v["pt_applicable"],
        )
        # amounts are never written to the audit trail, only that a salary was set and from when
        _audit(
            request,
            "payroll.salary.assign",
            "payroll.salaryassignment",
            assignment.id,
            {"person": person.employee_code, "valid_from": assignment.valid_from.isoformat()},
        )
        assignment = SalaryAssignment.objects.prefetch_related("lines__component").get(pk=assignment.pk)
        return Response(salary_json(assignment), status=status.HTTP_201_CREATED)


class RunList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view", "POST": "payroll.manage"}

    def get(self, request):
        runs = in_plants(PayrollRun.objects.select_related("plant"), request.user)
        return Response([run_json(r) for r in runs[:100]])

    @transaction.atomic
    def post(self, request):
        data = RunInput(data=request.data)
        data.is_valid(raise_exception=True)
        require_plant(request.user, data.validated_data["plant"].id)
        run = _rules(services.create_run, created_by=request.user.id, **data.validated_data)
        _audit(request, "payroll.run.create", "payroll.payrollrun", run.id, {"month": f"{run.year}-{run.month:02d}"})
        return Response(run_json(run), status=status.HTTP_201_CREATED)


def _run(request, pk) -> PayrollRun:
    """The run, if it is for a plant this login may see."""
    return get_object_or_404(in_plants(PayrollRun.objects.select_related("plant"), request.user), pk=pk)


class RunDetail(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        run = _run(request, pk)
        slips = run.payslips.select_related("person").order_by("person__employee_code")
        return Response({**run_json(run), "payslips": [payslip_row(s) for s in slips]})


class RunCheck(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        return Response(reports.run_check(_run(request, pk)))


class RunGenerate(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "payroll.manage"}

    @transaction.atomic
    def post(self, request, pk):
        run = _run(request, pk)
        allow = request.data.get("allow_unresolved") is True
        summary = _rules(services.generate, run, allow_unresolved=allow, generated_by=request.user.id)
        _audit(
            request,
            "payroll.run.generate",
            "payroll.payrollrun",
            run.id,
            {"payslips": summary["payslips"], "accepted_unresolved_days": allow},
        )
        return Response(run_json(run))


class RunApprove(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "payroll.approve"}

    @transaction.atomic
    def post(self, request, pk):
        run = _rules(services.approve, _run(request, pk), approved_by=request.user.id)
        _audit(request, "payroll.run.approve", "payroll.payrollrun", run.id, {"month": f"{run.year}-{run.month:02d}"})
        return Response(run_json(run))


class PayslipDetail(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        slips = Payslip.objects.select_related("person", "run__plant").prefetch_related("lines")
        slip = get_object_or_404(in_plants(slips, request.user, "run__plant_id"), pk=pk)
        return Response(payslip_json(slip))


def _pdf(data: bytes, filename: str) -> HttpResponse:
    response = HttpResponse(data, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _approved(run: PayrollRun) -> None:
    if run.status != PayrollRun.Status.APPROVED:
        raise RuleBroken("Payslips can be downloaded once the run is approved.")


class PayslipPdf(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        slips = Payslip.objects.select_related("person", "run__plant", "tenant").prefetch_related("lines")
        slip = get_object_or_404(in_plants(slips, request.user, "run__plant_id"), pk=pk)
        _approved(slip.run)
        name = f"payslip-{slip.person.employee_code}-{slip.run.year}-{slip.run.month:02d}.pdf"
        return _pdf(pdf.payslip_pdf([slip]), name)


class RunPayslipsPdf(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        run = _run(request, pk)
        _approved(run)
        slips = list(
            run.payslips.select_related("person", "run__plant", "tenant")
            .prefetch_related("lines")
            .order_by("person__employee_code")
        )
        if not slips:
            raise RuleBroken("This run has no payslips.")
        name = f"payslips-{run.year}-{run.month:02d}-{run.plant.name.lower().replace(' ', '-')}.pdf"
        return _pdf(pdf.payslip_pdf(slips), name)


def _safe_cell(value) -> str:
    """Spreadsheets run a cell that starts with = + - @ as a formula; a name never needs to."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def _advice(request, pk):
    if "people.sensitive.view" not in permissions_for(request.user):
        raise PermissionDenied("You may not see bank account details.")
    run = _run(request, pk)
    rows, skipped = _rules(services.bank_advice, run)
    return run, rows, skipped


class BankAdvice(APIView):
    """Preview of the bank file: counts, total and who is skipped. Account numbers are never shown here."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        _, rows, skipped = _advice(request, pk)
        total = sum((r["amount"] for r in rows), Decimal("0"))
        return Response({"count": len(rows), "total": f"{total:.2f}", "skipped": skipped})


class BankAdviceCsv(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        run, rows, _ = _advice(request, pk)
        name = f"bank-advice-{run.year}-{run.month:02d}-{run.plant.name.lower().replace(' ', '-')}.csv"
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        out = csv.writer(response, lineterminator="\n")
        out.writerow(
            ["Sr", "Employee code", "Beneficiary name", "Account number", "IFSC", "Bank", "Amount", "Narration"]
        )
        for i, r in enumerate(rows, 1):
            out.writerow(
                [i, r["employee_code"], _safe_cell(r["name"]), r["account_number"], r["ifsc"], _safe_cell(r["bank"]),
                 f"{r['amount']:.2f}", r["narration"]]
            )  # fmt: skip
        _audit(request, "payroll.bank_advice.download", "payroll.payrollrun", run.id, {"people": len(rows)})
        return response


def _returns(request, pk):
    if "people.sensitive.view" not in permissions_for(request.user):
        raise PermissionDenied("You may not see statutory numbers.")
    run = _run(request, pk)
    return run, _rules(services.return_files, run)


class ReturnFiles(APIView):
    """Preview of the PF and ESI files: counts and who is left out. Identifiers are never shown here."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        _, data = _returns(request, pk)
        return Response(
            {
                "pf": {"count": len(data["pf"]), "skipped": data["pf_skipped"]},
                "esi": {"count": len(data["esi"]), "skipped": data["esi_skipped"]},
            }
        )


def _plain(x) -> str:
    return str(int(x)) if x == x.to_integral_value() else f"{x:.2f}"


class PfEcr(APIView):
    """EPFO electronic challan cum return text file: one `#~#` separated line per member."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        run, data = _returns(request, pk)
        lines = [
            "#~#".join(
                [
                    r["uan"], r["name"], _plain(r["gross"]), _plain(r["epf_wage"]), _plain(r["eps_wage"]),
                    _plain(r["edli_wage"]), _plain(r["epf_ee"]), _plain(r["eps_er"]), _plain(r["diff_er"]),
                    str(r["ncp_days"]), "0",
                ]
            )
            for r in data["pf"]
        ]  # fmt: skip
        response = HttpResponse("\n".join(lines) + ("\n" if lines else ""), content_type="text/plain; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="pf-ecr-{run.year}-{run.month:02d}-{_slug(run)}.txt"'
        _audit(
            request,
            "payroll.return_file.download",
            "payroll.payrollrun",
            run.id,
            {"file": "pf-ecr", "people": len(lines)},
        )
        return response


def _slug(run) -> str:
    return run.plant.name.lower().replace(" ", "-")


class EsiReturn(APIView):
    """Monthly ESI contribution details, in the columns of the ESIC upload template."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        run, data = _returns(request, pk)
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="esi-return-{run.year}-{run.month:02d}-{_slug(run)}.csv"'
        )
        out = csv.writer(response, lineterminator="\n")
        out.writerow(
            ["IP number", "IP name", "Days worked", "Total monthly wages", "Reason for zero days", "Last working day"]
        )
        for r in data["esi"]:
            out.writerow([r["number"], _safe_cell(r["name"]), r["days"], _plain(r["wages"]), "", ""])
        _audit(
            request,
            "payroll.return_file.download",
            "payroll.payrollrun",
            run.id,
            {"file": "esi", "people": len(data["esi"])},
        )
        return response


class Loans(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view", "POST": "payroll.manage"}

    def get(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        repaid = services.recovered(person)
        return Response([loan_json(x, repaid.get(str(x.id), Decimal("0"))) for x in Loan.objects.filter(person=person)])

    @transaction.atomic
    def post(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        data = LoanInput(data=request.data)
        data.is_valid(raise_exception=True)
        loan = _rules(services.give_loan, person=person, created_by=request.user.id, **data.validated_data)
        # amounts stay out of the audit trail, as for salaries
        _audit(request, "payroll.loan.create", "payroll.loan", loan.id, {"person": person.employee_code})
        return Response(loan_json(loan, Decimal("0")), status=status.HTTP_201_CREATED)


class LoanCancel(APIView):
    """Stops further recovery. What was already taken stays taken."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "payroll.manage"}

    @transaction.atomic
    def post(self, request, pk):
        loan = get_object_or_404(Loan.objects.select_for_update(), pk=pk)
        person = get_visible_person(request.user, loan.person_id)
        loan.status = Loan.Status.CANCELLED
        loan.save(update_fields=["status", "updated_at"])
        _audit(request, "payroll.loan.cancel", "payroll.loan", loan.id, {"person": person.employee_code})
        return Response(loan_json(loan, services.recovered(person).get(str(loan.id), Decimal("0"))))


def _who(row) -> dict:
    return {"employee_code": row["person"].employee_code, "name": row["person"].full_name}


def _report_plant(request) -> Plant:
    try:
        plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
    except serializers.ValidationError:
        raise RuleBroken("Choose a plant.") from None
    require_plant(request.user, plant_id)
    return get_object_or_404(Plant, pk=plant_id)


class BonusReport(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request):
        plant = _report_plant(request)
        try:
            year = serializers.IntegerField(min_value=2000, max_value=2100).run_validation(
                request.query_params.get("year")
            )
        except serializers.ValidationError:
            raise RuleBroken("Give the year the financial year starts in.") from None
        data = _rules(reports.bonus, plant, year)
        rows = [
            _who(r) | {"days": f"{r['days']:.1f}", "wage": f"{r['wage']:.2f}", "bonus": f"{r['bonus']:.2f}"}
            for r in data["rows"]
        ]
        return Response({"rows": rows, "total": f"{data['total']:.2f}"})


class GratuityReport(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request):
        plant = _report_plant(request)
        raw = request.query_params.get("on")
        try:
            on = serializers.DateField().run_validation(raw) if raw else timezone.localdate()
        except serializers.ValidationError:
            raise RuleBroken("Give the date as YYYY-MM-DD.") from None
        data = _rules(reports.gratuity, plant, on)
        rows = [
            _who(r)
            | {
                "joined": r["joined"],
                "years": int(r["years"]),
                "eligible": r["eligible"],
                "wage": f"{r['wage']:.2f}",
                "amount": f"{r['amount']:.2f}",
            }
            for r in data["rows"]
        ]
        return Response({"on": on, "rows": rows, "total": f"{data['total']:.2f}"})


class Variance(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, pk):
        data = reports.variance(_run(request, pk))
        rows = [
            _who(r) | {"before": f"{r['before']:.2f}", "now": f"{r['now']:.2f}", "change": f"{r['change']:.2f}"}
            for r in data["rows"]
        ]
        return Response({"previous": data["previous"], "rows": rows})


class Settlement(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        try:
            raw = request.query_params.get("on")
            on = serializers.DateField().run_validation(raw) if raw else person.exited_on or timezone.localdate()
        except serializers.ValidationError:
            raise RuleBroken("Give the date as YYYY-MM-DD.") from None
        data = reports.settlement(person, on)
        owed = data["gratuity"]
        return Response(
            {
                "on": on,
                "gratuity": None
                if owed is None
                else {"years": int(owed["years"]), "eligible": owed["eligible"], "amount": f"{owed['amount']:.2f}"},
                "loans_outstanding": f"{data['loans']:.2f}",
                "leave_left": [x | {"days": f"{x['days']:.1f}"} for x in data["leave"]],
                "assets_not_returned": data["assets"],
            }
        )


def _own_slips(user):
    """The signed-in employee's payslips from approved runs. No permission: it only ever touches that person."""
    if not user.person_id:
        raise NotFound("This login is not linked to an employee.")
    return (
        Payslip.objects.filter(person_id=user.person_id, run__status=PayrollRun.Status.APPROVED)
        .select_related("person", "run__plant", "tenant")
        .prefetch_related("lines")
        .order_by("-run__year", "-run__month")
    )


class MyPayslips(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response([payslip_json(s) for s in _own_slips(request.user)[:60]])


class MyPayslipPdf(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        slip = get_object_or_404(_own_slips(request.user), pk=pk)
        name = f"payslip-{slip.person.employee_code}-{slip.run.year}-{slip.run.month:02d}.pdf"
        return _pdf(pdf.payslip_pdf([slip]), name)


def structure_json(s) -> dict:
    lines = [
        {
            "component": {"id": str(x.component_id), "code": x.component.code, "name": x.component.name},
            "amount": format(x.amount, ".2f"),
            "percent": format(x.percent, ".2f") if x.percent is not None else None,
            "percent_of": str(x.percent_of_id) if x.percent_of_id else None,
        }
        for x in s.lines.all()
    ]
    return {
        "id": str(s.id),
        "name": s.name,
        "pf_applicable": s.pf_applicable,
        "esi_applicable": s.esi_applicable,
        "pt_applicable": s.pt_applicable,
        "lines": lines,
    }


class StructureInput(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    pf_applicable = serializers.BooleanField(default=True)
    esi_applicable = serializers.BooleanField(default=True)
    pt_applicable = serializers.BooleanField(default=True)
    lines = serializers.ListField(child=serializers.DictField(), allow_empty=False)

    def validate_name(self, value):
        value = value.strip()
        same = SalaryStructure.objects.filter(name__iexact=value)
        if self.context.get("exclude"):
            same = same.exclude(pk=self.context["exclude"])
        if same.exists():
            raise serializers.ValidationError("A structure with this name already exists.")
        return value


def _structure_pairs(lines) -> list:
    """[(component, amount, percent, percent_of)] from the request. A line is a fixed amount, or a percentage of a
    fixed line in the same structure; the rupee amount of a percentage line is worked out here, when saved."""
    bad = serializers.ValidationError({"lines": "Each line needs a different, active pay component."})
    parsed, seen = [], set()
    for line in lines:
        comp = PayComponent.objects.filter(pk=line.get("component"), is_active=True).first()
        if comp is None or comp.id in seen:
            raise bad
        seen.add(comp.id)
        has_amount = line.get("amount") not in (None, "")
        has_percent = line.get("percent") not in (None, "") or line.get("percent_of") not in (None, "")
        if has_amount == has_percent:
            raise serializers.ValidationError(
                {"lines": "Each line is either an amount or a percentage of another line."}
            )
        try:
            number = Decimal(str(line.get("amount") if has_amount else line.get("percent")))
        except ArithmeticError:
            raise serializers.ValidationError({"lines": "Each line needs an amount."}) from None
        if number <= 0 or (has_percent and number > 100):
            raise serializers.ValidationError({"lines": "Amounts must be above zero, and a percentage at most 100."})
        parsed.append((comp, number, has_percent, str(line.get("percent_of") or "")))
    fixed = {c.id: n for c, n, is_percent, _ in parsed if not is_percent}
    pairs = []
    for comp, number, is_percent, of in parsed:
        if not is_percent:
            pairs.append((comp, number, None, None))
            continue
        base = next((c for c in (p[0] for p in parsed) if str(c.id) == of), None)
        if base is None or base.id not in fixed:
            raise serializers.ValidationError(
                {"lines": "A percentage must be of a fixed-amount line in the same structure."}
            )
        pairs.append((comp, services.rupee(fixed[base.id] * number / 100), number, base))
    return pairs


def _create_lines(s, pairs) -> None:
    SalaryStructureLine.objects.bulk_create(
        [
            SalaryStructureLine(tenant_id=s.tenant_id, structure=s, component=c, amount=a, percent=p, percent_of=base)
            for c, a, p, base in pairs
        ]
    )


class StructureList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view", "POST": "payroll.manage"}

    def get(self, request):
        rows = SalaryStructure.objects.prefetch_related("lines__component")
        return Response([structure_json(s) for s in rows])

    @transaction.atomic
    def post(self, request):
        data = StructureInput(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        pairs = _structure_pairs(v["lines"])
        s = SalaryStructure.objects.create(
            name=v["name"],
            pf_applicable=v["pf_applicable"],
            esi_applicable=v["esi_applicable"],
            pt_applicable=v["pt_applicable"],
        )
        _create_lines(s, pairs)
        _audit(request, "payroll.structure.create", "payroll.salarystructure", s.id, {"name": s.name})
        s = SalaryStructure.objects.prefetch_related("lines__component").get(pk=s.pk)
        return Response(structure_json(s), status=status.HTTP_201_CREATED)


class StructureDetail(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"PUT": "payroll.manage", "DELETE": "payroll.manage"}

    @transaction.atomic
    def put(self, request, pk):
        s = get_object_or_404(SalaryStructure, pk=pk)
        data = StructureInput(data=request.data, context={"exclude": s.pk})
        data.is_valid(raise_exception=True)
        v = data.validated_data
        pairs = _structure_pairs(v["lines"])
        s.name, s.pf_applicable, s.esi_applicable, s.pt_applicable = (
            v["name"], v["pf_applicable"], v["esi_applicable"], v["pt_applicable"],
        )  # fmt: skip
        s.save()
        s.lines.all().delete()
        _create_lines(s, pairs)
        _audit(request, "payroll.structure.update", "payroll.salarystructure", s.id, {"name": s.name})
        s = SalaryStructure.objects.prefetch_related("lines__component").get(pk=s.pk)
        return Response(structure_json(s))

    @transaction.atomic
    def delete(self, request, pk):
        s = get_object_or_404(SalaryStructure, pk=pk)
        _audit(request, "payroll.structure.delete", "payroll.salarystructure", s.id, {"name": s.name})
        s.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


STATEMENT_NOTE = (
    "A summary of approved payslips for the financial year, for the employee's records and tax filing. "
    "It is not the official Form 16, which the company issues from the tax portal after quarterly returns."
)


def _statement_json(data: dict) -> dict:
    def money(d):
        return {k: format(v, ".2f") for k, v in d.items()}

    months = [{**m, **money({k: m[k] for k in ("gross", "pf", "tds", "deductions", "net")})} for m in data["months"]]
    return {
        "financial_year": data["financial_year"],
        "months": months,
        "totals": money(data["totals"]),
        "note": STATEMENT_NOTE,
    }


def _year_param(request) -> int:
    try:
        return serializers.IntegerField(min_value=2000, max_value=2100).run_validation(request.query_params.get("year"))
    except serializers.ValidationError:
        raise RuleBroken("Give the year the financial year starts in.") from None


class PersonTaxStatement(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view"}

    def get(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        year = _year_param(request)
        return Response(_statement_json(reports.tax_statement(person, year)))


class MyTaxStatement(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.person_id:
            raise NotFound("This login is not linked to an employee.")
        person = get_object_or_404(Person, pk=request.user.person_id)
        return Response(_statement_json(reports.tax_statement(person, _year_param(request))))


def _declaration_json(person, year: int) -> dict:
    rule = services.rule_for("tds_old", date(year, 4, 1))
    limits = (rule.rules.get("deduction_limits", {}) if rule else {}) or {}
    declaration = TaxDeclaration.objects.filter(person=person, year=year).first()
    return {
        "year": year,
        "financial_year": f"{year}-{str(year + 1)[2:]}",
        "regime": declaration.regime if declaration else "new",
        "deductions": declaration.deductions if declaration else {},
        "limits": {k: str(v) for k, v in limits.items()},
        "old_regime_available": rule is not None,
        "counted": format(services.counted_deductions(declaration, limits), ".2f"),
    }


def _save_declaration(request, person, year: int) -> dict:
    rule = services.rule_for("tds_old", date(year, 4, 1))
    limits = (rule.rules.get("deduction_limits", {}) if rule else {}) or {}
    regime = request.data.get("regime")
    if regime not in TaxDeclaration.Regime.values:
        raise serializers.ValidationError({"regime": "Choose the new or the old regime."})
    if regime == "old" and rule is None:
        raise serializers.ValidationError({"regime": "The company has not set up the old regime for this year."})
    declared = request.data.get("deductions") or {}
    if not isinstance(declared, dict):
        raise serializers.ValidationError({"deductions": "Give each section and its amount."})
    clean = {}
    for section, amount in declared.items():
        if section not in limits:
            raise serializers.ValidationError({"deductions": f"{section} is not a section the company allows."})
        try:
            value = Decimal(str(amount))
        except ArithmeticError:
            raise serializers.ValidationError({"deductions": f"{section}: give an amount."}) from None
        if value < 0 or value > Decimal("1000000000"):
            raise serializers.ValidationError({"deductions": f"{section}: give an amount of 0 or more."})
        if value:
            clean[section] = format(value, "f")
    TaxDeclaration.objects.update_or_create(
        person=person,
        year=year,
        defaults={"regime": regime, "deductions": clean, "updated_by_id": request.user.id},
    )
    _audit(request, "payroll.tax_declaration.set", "people.person", person.id, {"year": year, "regime": regime})
    return _declaration_json(person, year)


class PersonTaxDeclaration(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "payroll.view", "PUT": "payroll.manage"}

    def get(self, request, person_id):
        return Response(_declaration_json(get_visible_person(request.user, person_id), _year_param(request)))

    @transaction.atomic
    def put(self, request, person_id):
        return Response(_save_declaration(request, get_visible_person(request.user, person_id), _year_param(request)))


class MyTaxDeclaration(APIView):
    permission_classes = [IsAuthenticated]

    def _person(self, request):
        if not request.user.person_id:
            raise NotFound("This login is not linked to an employee.")
        return get_object_or_404(Person, pk=request.user.person_id)

    def get(self, request):
        year = _year_param(request)
        return Response(_declaration_json(self._person(request), year))

    @transaction.atomic
    def put(self, request):
        year = _year_param(request)
        return Response(_save_declaration(request, self._person(request), year))
