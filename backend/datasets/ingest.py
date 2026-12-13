from django.core.files.base import ContentFile
from django.db import transaction

from . import services as svc
from .models import DataImport, Dataset, DatasetColumn, DatasetVersion, DataQualityReport


def _save_quality(dataset, version, df, dtypes):
    q = svc.quality_report(df, dtypes)
    DataQualityReport.objects.create(dataset=dataset, version=version, **q)
    return q


def create_dataset(organization, user, fileobj, filename, name=None, size=None, is_demo=False):
    """Parse, type, quality-check and store an upload as version 1 (the untouched original)."""
    try:
        df = svc.read_table(fileobj, filename, size)
    except svc.DatasetError as exc:
        # Logged outside any transaction so the failure record survives the error.
        DataImport.objects.create(organization=organization, filename=filename[:255], status="failed", message=str(exc)[:500], created_by=user)
        raise
    return _store_dataset(organization, user, fileobj, filename, name, is_demo, df)


@transaction.atomic
def _store_dataset(organization, user, fileobj, filename, name, is_demo, df):
    dtypes = svc.detect_dtypes(df)
    mapping = svc.auto_mapping(df, dtypes)
    dataset = Dataset.objects.create(
        organization=organization,
        name=(name or filename.rsplit(".", 1)[0])[:200],
        source_filename=filename[:255],
        mapping=mapping,
        row_count=len(df),
        col_count=len(df.columns),
        is_demo=is_demo,
        created_by=user,
    )
    DatasetColumn.objects.bulk_create([DatasetColumn(dataset=dataset, name=c, dtype=dtypes[c], position=i) for i, c in enumerate(df.columns)])
    version = DatasetVersion(dataset=dataset, number=1, kind="original", row_count=len(df), note="Original upload", created_by=user)
    fileobj.seek(0)
    version.original_file.save(filename, ContentFile(fileobj.read()), save=False)
    version.file.save("v1.csv", ContentFile(svc.to_csv_bytes(df)), save=False)
    version.save()
    dataset.current_version = version
    dataset.save(update_fields=["current_version"])
    q = _save_quality(dataset, version, df, dtypes)
    DataImport.objects.create(dataset=dataset, organization=organization, filename=filename[:255], status="success", message=f"{len(df):,} rows, {len(df.columns)} columns", rows=len(df), created_by=user)
    return dataset, q


@transaction.atomic
def create_cleaned_version(dataset, user, cleaned_df, dtypes, summary):
    number = (dataset.versions.order_by("-number").values_list("number", flat=True).first() or 0) + 1
    note = f"Cleaned: {summary['duplicates_removed']} duplicates, {summary['invalid_rows_removed']} invalid rows removed"
    version = DatasetVersion(dataset=dataset, number=number, kind="cleaned", row_count=len(cleaned_df), note=note[:300], created_by=user)
    version.file.save(f"v{number}.csv", ContentFile(svc.to_csv_bytes(cleaned_df)), save=False)
    version.save()
    dataset.current_version = version
    dataset.row_count = len(cleaned_df)
    dataset.save(update_fields=["current_version", "row_count", "updated_at"])
    _save_quality(dataset, version, cleaned_df, dtypes)
    return version
