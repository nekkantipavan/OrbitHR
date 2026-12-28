from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("payroll", "0012_tax_declaration")]
    operations = [enable_tenant_rls("payroll_taxdeclaration")]
