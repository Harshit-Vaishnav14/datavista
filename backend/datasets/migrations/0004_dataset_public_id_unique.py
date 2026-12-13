import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("datasets", "0003_populate_public_id")]
    operations = [migrations.AlterField(model_name="dataset", name="public_id", field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True))]
