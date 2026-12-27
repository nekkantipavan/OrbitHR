from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("assets", "0001_asset")]
    operations = [enable_tenant_rls("assets_asset"), enable_tenant_rls("assets_assetissue")]
