import uuid

from django.db import migrations


def fill(apps, schema_editor):
    Dataset = apps.get_model("datasets", "Dataset")
    for ds in Dataset.objects.filter(public_id__isnull=True).iterator():
        ds.public_id = uuid.uuid4()
        ds.save(update_fields=["public_id"])


class Migration(migrations.Migration):
    dependencies = [("datasets", "0002_dataset_public_id")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
