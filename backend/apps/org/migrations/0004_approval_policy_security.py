from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("org", "0003_approval_policy")]
    operations = [enable_tenant_rls("org_approvalpolicy")]
