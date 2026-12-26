from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("accounts", "0005_userplant")]
    operations = [enable_tenant_rls("accounts_userplant")]
