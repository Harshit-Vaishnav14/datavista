import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("datasets", "0001_initial")]
    operations = [migrations.AddField(model_name="dataset", name="public_id", field=models.UUIDField(null=True, editable=False))]
