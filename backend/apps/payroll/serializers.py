from decimal import Decimal

from rest_framework import serializers

from apps.org.models import Plant

from .models import PayComponent, PayrollRun, Payslip, SalaryAssignment, StatutoryRule


def money(value) -> str | None:
    return None if value is None else format(Decimal(value), ".2f")


class PayComponentSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayComponent
        fields = ["id", "code", "name", "kind", "pf_wage", "esi_wage", "prorate", "sort_order", "is_active"]
        read_only_fields = ["id"]

    def validate_code(self, value):
        value = value.strip().upper()
        if self.instance is not None:
            if value != self.instance.code:
                raise serializers.ValidationError("A component's code cannot change.")
            return value
        if PayComponent.objects.filter(code=value).exists():
            raise serializers.ValidationError("A component with this code already exists.")
        return value

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        if self.instance is not None and "kind" in attrs and attrs["kind"] != self.instance.kind:
            raise serializers.ValidationError({"kind": "A component cannot change between earning and deduction."})
        if kind == "deduction" and (attrs.get("pf_wage") or attrs.get("esi_wage")):
            raise serializers.ValidationError("Only earnings can count towards PF or ESI wages.")
        return attrs


class StatutoryRuleSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=StatutoryRule.Kind.choices)
    state = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    effective_from = serializers.DateField()
    rules = serializers.JSONField()


def rule_json(rule: StatutoryRule) -> dict:
    return {
        "id": str(rule.id),
        "kind": rule.kind,
        "state": rule.state,
        "effective_from": rule.effective_from,
        "rules": rule.rules,
    }


class SalaryLineInput(serializers.Serializer):
    component = serializers.PrimaryKeyRelatedField(queryset=PayComponent.objects.filter(is_active=True))
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)


class SalaryInput(serializers.Serializer):
    valid_from = serializers.DateField()
    lines = SalaryLineInput(many=True, allow_empty=False)
    pf_applicable = serializers.BooleanField(default=True)
    esi_applicable = serializers.BooleanField(default=True)
    pt_applicable = serializers.BooleanField(default=True)


def salary_json(a: SalaryAssignment) -> dict:
    return {
        "id": str(a.id),
        "valid_from": a.valid_from,
        "valid_to": a.valid_to,
        "pf_applicable": a.pf_applicable,
        "esi_applicable": a.esi_applicable,
        "pt_applicable": a.pt_applicable,
        "lines": [
            {
                "component": {
                    "id": str(x.component_id),
                    "code": x.component.code,
                    "name": x.component.name,
                    "kind": x.component.kind,
                },
                "amount": money(x.amount),
            }
            for x in sorted(a.lines.all(), key=lambda x: (x.component.sort_order, x.component.code))
        ],
        "monthly_gross": money(sum((x.amount for x in a.lines.all() if x.component.kind == "earning"), Decimal("0"))),
    }


class RunInput(serializers.Serializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100)
    month = serializers.IntegerField(min_value=1, max_value=12)
    plant = serializers.PrimaryKeyRelatedField(queryset=Plant.objects.all())


def run_json(run: PayrollRun) -> dict:
    return {
        "id": str(run.id),
        "year": run.year,
        "month": run.month,
        "plant": {"id": str(run.plant_id), "name": run.plant.name},
        "status": run.status,
        "created_by_id": str(run.created_by_id),
        "generated_by_id": str(run.generated_by_id) if run.generated_by_id else None,
        "generated_at": run.generated_at,
        "approved_by_id": str(run.approved_by_id) if run.approved_by_id else None,
        "approved_at": run.approved_at,
        "summary": run.summary,
    }


def payslip_row(s: Payslip) -> dict:
    return {
        "id": str(s.id),
        "person": {"id": str(s.person_id), "employee_code": s.person.employee_code, "name": s.person.full_name},
        "paid_days": format(s.paid_days, ".1f"),
        "lop_days": format(s.lop_days, ".1f"),
        "gross": money(s.gross),
        "deductions": money(s.deductions),
        "net": money(s.net),
        "employer_cost": money(s.employer_cost),
        "warnings": len(s.snapshot.get("warnings", [])),
    }


def payslip_json(s: Payslip) -> dict:
    return {
        **payslip_row(s),
        "run": run_json(s.run),
        "days_in_month": s.days_in_month,
        "snapshot": s.snapshot,
        "lines": [
            {"code": x.code, "name": x.name, "kind": x.kind, "amount": money(x.amount), "basis": x.basis}
            for x in s.lines.all()
        ],
    }


class LoanInput(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    instalment = serializers.DecimalField(max_digits=12, decimal_places=2)
    starts_on = serializers.DateField()
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


def loan_json(loan, repaid) -> dict:
    left = max(loan.amount - repaid, 0)
    return {
        "id": str(loan.id),
        "amount": money(loan.amount),
        "instalment": money(loan.instalment),
        "starts_on": loan.starts_on,
        "note": loan.note,
        "recovered": money(repaid),
        "outstanding": money(left),
        "status": "repaid" if left == 0 else loan.status,
    }
