from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("shifts", "0001_initial")]
    operations = [enable_tenant_rls(t) for t in ("shifts_shift", "shifts_rotationpattern", "shifts_rotationstep")]
