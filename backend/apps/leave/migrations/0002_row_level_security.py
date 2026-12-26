from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("leave", "0001_initial")]
    operations = [enable_tenant_rls(t) for t in ("leave_leavetype", "leave_holiday", "leave_leaverequest")]
