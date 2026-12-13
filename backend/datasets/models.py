import uuid

from django.conf import settings
from django.db import models

from accounts.models import Organization


def storage_root(ds):
    """Guest files live in their own tree so they can be purged as a unit. None of it is ever served publicly."""
    return "guest_tmp" if ds.organization.is_guest else "datasets"


def version_path(instance, filename):
    ds = instance.dataset
    return f"{storage_root(ds)}/org_{ds.organization_id}/ds_{ds.id}/v{instance.number}_{instance.kind}.csv"


def original_path(instance, filename):
    ds = instance.dataset
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"{storage_root(ds)}/org_{ds.organization_id}/ds_{ds.id}/original_upload.{ext}"


class Dataset(models.Model):
    # Opaque identifier used in every API URL, so internal row numbers are never exposed or guessable.
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="datasets")
    name = models.CharField(max_length=200)
    source_filename = models.CharField(max_length=255)
    # role -> column name, e.g. {"date": "Order Date", "revenue": "Amount"}
    mapping = models.JSONField(default=dict, blank=True)
    row_count = models.PositiveIntegerField(default=0)
    col_count = models.PositiveIntegerField(default=0)
    is_demo = models.BooleanField(default=False)
    current_version = models.ForeignKey("DatasetVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "-created_at"])]


class DatasetVersion(models.Model):
    KINDS = [("original", "Original"), ("cleaned", "Cleaned")]
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    kind = models.CharField(max_length=10, choices=KINDS)
    file = models.FileField(upload_to=version_path)  # normalized CSV, every cell kept as text
    original_file = models.FileField(upload_to=original_path, null=True, blank=True)  # the upload exactly as received
    row_count = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("dataset", "number")]
        ordering = ["-number"]


class DatasetColumn(models.Model):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="columns")
    name = models.CharField(max_length=255)
    dtype = models.CharField(max_length=10)  # date | number | text
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position"]
        unique_together = [("dataset", "name")]


class DataImport(models.Model):
    dataset = models.ForeignKey(Dataset, null=True, on_delete=models.CASCADE, related_name="imports")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="imports")
    filename = models.CharField(max_length=255)
    status = models.CharField(max_length=10)  # success | failed
    message = models.CharField(max_length=500, blank=True)
    rows = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class DataQualityReport(models.Model):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="quality_reports")
    version = models.ForeignKey(DatasetVersion, on_delete=models.CASCADE, related_name="quality_reports")
    total_rows = models.PositiveIntegerField()
    total_cols = models.PositiveIntegerField()
    duplicate_rows = models.PositiveIntegerField()
    missing_values = models.PositiveIntegerField()
    invalid_records = models.PositiveIntegerField()
    score = models.FloatField()
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
