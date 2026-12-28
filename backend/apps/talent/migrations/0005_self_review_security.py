from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("talent", "0004_self_review")]
    operations = [enable_tenant_rls("talent_appraisalselfreview")]
