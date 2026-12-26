from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_roles")]
    operations = [enable_tenant_rls(table) for table in ("accounts_role", "accounts_rolepermission", "accounts_userrole")]
