from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("checklists", "0001_checklist")]
    operations = [enable_tenant_rls("checklists_templatetask"), enable_tenant_rls("checklists_task")]
