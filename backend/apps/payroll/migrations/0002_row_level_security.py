from django.db import migrations

from common.rls import enable_tenant_rls

TABLES = (
    "payroll_paycomponent",
    "payroll_salaryassignment",
    "payroll_salaryline",
    "payroll_statutoryrule",
    "payroll_payrollrun",
    "payroll_payslip",
    "payroll_payslipline",
)


class Migration(migrations.Migration):
    dependencies = [("payroll", "0001_initial")]
    operations = [enable_tenant_rls(t) for t in TABLES]
