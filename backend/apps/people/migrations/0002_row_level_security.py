from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("people", "0001_initial")]
    operations = [enable_tenant_rls("people_person"), enable_tenant_rls("people_employment")]
