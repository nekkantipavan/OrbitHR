from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("payroll", "0009_salary_structure")]
    operations = [enable_tenant_rls("payroll_salarystructure"), enable_tenant_rls("payroll_salarystructureline")]
