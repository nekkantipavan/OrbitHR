from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("comms", "0001_comms")]
    operations = [
        enable_tenant_rls("comms_ticket"),
        enable_tenant_rls("comms_ticketnote"),
        enable_tenant_rls("comms_announcement"),
    ]
