from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("expenses", "0001_claim")]
    operations = [enable_tenant_rls("expenses_expenseclaim")]
