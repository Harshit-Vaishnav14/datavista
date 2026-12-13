from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import audit
from accounts.guest import GuestLimitReached, current_session
from accounts.permissions import get_membership, require

from . import services as svc
from .ingest import create_cleaned_version, create_dataset
from .models import Dataset


def scoped_dataset(request, pk, perm="view"):
    m = require(request, perm)
    return m, get_object_or_404(Dataset.objects.select_related("current_version"), public_id=pk, organization=m.organization)


def quality_payload(dataset):
    q = dataset.quality_reports.filter(version=dataset.current_version).first() or dataset.quality_reports.first()
    if q is None:
        return None
    return {
        "version": q.version.number,
        "total_rows": q.total_rows,
        "total_cols": q.total_cols,
        "duplicate_rows": q.duplicate_rows,
        "missing_values": q.missing_values,
        "invalid_records": q.invalid_records,
        "score": q.score,
        "details": q.details,
    }


def dataset_summary(d):
    q = d.quality_reports.filter(version=d.current_version).first()
    return {
        "id": str(d.public_id),
        "name": d.name,
        "source_filename": d.source_filename,
        "rows": d.row_count,
        "columns": d.col_count,
        "is_demo": d.is_demo,
        "quality_score": q.score if q else None,
        "version": d.current_version.number if d.current_version else None,
        "created_at": d.created_at,
        "updated_at": d.updated_at,
    }


SUGGESTIONS = [
    ("Sales trend and period comparison", ("date", "revenue"), "Revenue over time with growth versus the previous period."),
    ("Profit and margin", ("date", "revenue", "cost"), "Profit, margin and expense share."),
    ("Top and declining products", ("date", "revenue", "product"), "Which products lead and which are shrinking."),
    ("Regional performance", ("date", "revenue", "region"), "Best and weakest regions."),
    ("Customer segments and churn", ("date", "revenue", "customer"), "RFM segments and customers likely to leave."),
    ("Revenue forecast", ("date", "revenue"), "Forecast with a prediction range (needs 6+ months or 30+ days)."),
    ("Average order value", ("date", "revenue", "order_id"), "Revenue per order and order counts."),
]


def suggestions(d):
    have = set((d.mapping or {}).keys())
    out = []
    for title, need, why in SUGGESTIONS:
        missing = [svc.ROLE_LABELS[r] for r in need if r not in have]
        out.append({"title": title, "description": why, "available": not missing, "missing": missing})
    return out


def dataset_detail(d):
    return {
        **dataset_summary(d),
        "suggestions": suggestions(d),
        "mapping": d.mapping,
        "columns": [{"name": c.name, "dtype": c.dtype} for c in d.columns.all()],
        "roles": [{"key": k, "label": svc.ROLE_LABELS[k], "type": svc.ROLE_TYPES.get(k, "text")} for k in svc.ROLES],
        "quality": quality_payload(d),
        "versions": [
            {"number": v.number, "kind": v.kind, "rows": v.row_count, "note": v.note, "created_at": v.created_at, "is_current": v.id == d.current_version_id}
            for v in d.versions.all()
        ],
    }


class DatasetListCreateView(APIView):
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        m = require(request, "view")
        rows = Dataset.objects.filter(organization=m.organization).select_related("current_version")
        return Response([dataset_summary(d) for d in rows])

    def post(self, request):
        m = require(request, "upload")
        f = request.FILES.get("file")
        if f is None:
            raise ValidationError({"file": "Choose a file to upload."})
        session = current_session(request)
        if session is not None:
            if f.size > settings.GUEST_MAX_UPLOAD_MB * 1024 * 1024:
                raise ValidationError({"file": f"Guest uploads are limited to {settings.GUEST_MAX_UPLOAD_MB} MB. Create a free account for larger files."})
            used = Dataset.objects.filter(organization=m.organization, is_demo=False).count()
            if used >= settings.GUEST_MAX_DATASETS:
                raise GuestLimitReached(f"Guest limit reached: {settings.GUEST_MAX_DATASETS} uploaded datasets per session. Create a free account to keep working.")
        if session is None and m.organization.plan == "free" and not m.organization.is_demo:
            if Dataset.objects.filter(organization=m.organization, is_demo=False).count() >= settings.FREE_MAX_DATASETS:
                raise ValidationError({"file": f"The free plan includes {settings.FREE_MAX_DATASETS} datasets. Delete one you no longer need, or upgrade for more."})
        try:
            dataset, _ = create_dataset(m.organization, request.user, f, f.name, request.data.get("name"), f.size)
        except svc.DatasetError as exc:
            raise ValidationError({"file": str(exc)})
        audit(request, "dataset.upload", organization=m.organization, target=dataset.name, detail={"rows": dataset.row_count})
        return Response(dataset_detail(dataset), status=status.HTTP_201_CREATED)


class DatasetDetailView(APIView):
    def get(self, request, pk):
        _, d = scoped_dataset(request, pk)
        return Response(dataset_detail(d))

    def delete(self, request, pk):
        m, d = scoped_dataset(request, pk, "delete")
        name = d.name
        for v in d.versions.all():
            v.file.delete(save=False)
            if v.original_file:
                v.original_file.delete(save=False)
        d.current_version = None
        d.save(update_fields=["current_version"])
        d.delete()
        audit(request, "dataset.delete", organization=m.organization, target=name)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DatasetPreviewView(APIView):
    def get(self, request, pk):
        _, d = scoped_dataset(request, pk)
        try:
            limit = max(1, min(int(request.query_params.get("limit", 50)), 200))
        except ValueError:
            limit = 50
        version = d.current_version
        if request.query_params.get("version"):
            version = get_object_or_404(d.versions, number=request.query_params["version"])
        with version.file.open("rb") as fh:
            raw = svc.read_normalized(fh)
        head = raw.head(limit)
        return Response({"columns": list(raw.columns), "rows": head.values.tolist(), "total_rows": len(raw), "shown": len(head), "version": version.number})


class DatasetMappingView(APIView):
    parser_classes = [JSONParser]

    def patch(self, request, pk):
        m, d = scoped_dataset(request, pk, "clean")
        dtypes = {c.name: c.dtype for c in d.columns.all()}
        try:
            mapping = svc.validate_mapping(request.data.get("mapping"), list(dtypes), dtypes)
        except svc.DatasetError as exc:
            raise ValidationError({"mapping": str(exc)})
        d.mapping = mapping
        d.save(update_fields=["mapping", "updated_at"])
        audit(request, "dataset.mapping", organization=m.organization, target=d.name, detail=mapping)
        return Response(dataset_detail(d))


class DatasetCleanView(APIView):
    """POST {options, apply}. Without apply=true this only previews; the original version is never overwritten."""

    parser_classes = [JSONParser]

    def post(self, request, pk):
        m, d = scoped_dataset(request, pk, "clean")
        options = request.data.get("options") or {}
        if not isinstance(options, dict):
            raise ValidationError({"options": "Options must be an object."})
        options = {k: bool(v) for k, v in options.items() if k in svc.DEFAULT_CLEAN_OPTIONS}
        with d.current_version.file.open("rb") as fh:
            raw = svc.read_normalized(fh)
        dtypes = {c.name: c.dtype for c in d.columns.all()}
        cleaned, summary = svc.clean_frame(raw, dtypes, d.mapping, options)
        if cleaned.empty:
            raise ValidationError({"error": "Cleaning would remove every row. Adjust the options or the column mapping."})
        if request.data.get("apply") is True:
            version = create_cleaned_version(d, request.user, cleaned, dtypes, summary)
            audit(request, "dataset.clean", organization=m.organization, target=d.name, detail={**{k: v for k, v in summary.items() if k != "examples"}, "version": version.number})
            return Response({"applied": True, "summary": summary, "dataset": dataset_detail(Dataset.objects.get(pk=d.pk))})
        return Response({"applied": False, "summary": summary})


class DatasetRestoreView(APIView):
    def post(self, request, pk, number):
        m, d = scoped_dataset(request, pk, "clean")
        version = get_object_or_404(d.versions, number=number)
        d.current_version = version
        d.row_count = version.row_count
        d.save(update_fields=["current_version", "row_count", "updated_at"])
        audit(request, "dataset.restore_version", organization=m.organization, target=d.name, detail={"version": number})
        return Response(dataset_detail(Dataset.objects.get(pk=d.pk)))


class DatasetImportsView(APIView):
    def get(self, request):
        m = get_membership(request)
        require(request, "view")
        from .models import DataImport

        rows = DataImport.objects.select_related("dataset").filter(organization=m.organization)[:100]
        return Response([{"id": r.id, "filename": r.filename, "status": r.status, "message": r.message, "rows": r.rows, "created_at": r.created_at, "dataset": str(r.dataset.public_id) if r.dataset else None} for r in rows])
