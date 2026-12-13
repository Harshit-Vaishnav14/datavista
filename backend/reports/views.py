from django.conf import settings
import re

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from accounts.audit import audit
from accounts.permissions import require
from analytics import engine
from django.core.exceptions import ValidationError as DjangoValidationError

from accounts.guest import consume
from datasets.models import Dataset
from datasets.services import DatasetError

from .builders import BUILDERS, collect


class ReportExportView(APIView):
    def get(self, request):
        m = require(request, "export")
        q = request.query_params
        fmt = q.get("format", "pdf")
        if fmt not in BUILDERS:
            raise ValidationError({"format": "Choose csv, xlsx or pdf."})
        try:
            dataset = Dataset.objects.select_related("current_version").get(public_id=q.get("dataset", ""), organization=m.organization)
        except (Dataset.DoesNotExist, ValueError, DjangoValidationError):
            raise ValidationError({"dataset": "Choose one of your datasets."})
        try:
            data = collect(dataset, q.get("range", "last_30_days"), q.get("start"), q.get("end"), q.get("type", "executive"))
        except (engine.AnalyticsError, DatasetError) as exc:
            raise ValidationError({"error": str(exc)})
        consume(request, "exports", settings.GUEST_MAX_EXPORTS, "report exports")
        build, content_type, ext = BUILDERS[fmt]
        body = build(m.organization.name, dataset, data)
        safe = (re.sub(r"[^A-Za-z0-9_-]+", "_", dataset.name).strip("_") or "report") + "_" + data["report_type"]
        resp = HttpResponse(body, content_type=content_type)
        resp["Content-Disposition"] = f'attachment; filename="{safe}_{data["period"]["key"]}.{ext}"'
        audit(request, "report.export", organization=m.organization, target=dataset.name, detail={"format": fmt, "range": data["period"]["key"]})
        return resp
