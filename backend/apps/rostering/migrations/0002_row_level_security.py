from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("rostering", "0001_initial")]
    operations = [enable_tenant_rls("rostering_rosteroverride")]
