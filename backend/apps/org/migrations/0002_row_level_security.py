from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("org", "0001_initial")]
    operations = [
        enable_tenant_rls(table)
        for table in ("org_legalentity", "org_plant", "org_orgunit", "org_costcentre", "org_designation", "org_grade")
    ]
