from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import require
import uuid

from datasets.models import Dataset
from datasets.services import DatasetError

from . import anomaly, engine, forecast, insights, ml


def get_dataset(request, perm="view"):
    m = require(request, perm)
    raw = request.query_params.get("dataset")
    try:
        pk = uuid.UUID(str(raw))
    except (TypeError, ValueError):
        raise ValidationError({"dataset": "Choose a dataset."})
    return m, get_object_or_404(Dataset.objects.select_related("current_version"), public_id=pk, organization=m.organization)


def run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (engine.AnalyticsError, DatasetError) as exc:
        raise ValidationError({"error": str(exc), "code": getattr(exc, "code", "analytics_error")})


def range_args(request):
    q = request.query_params
    return q.get("range", "last_30_days"), q.get("start"), q.get("end")


class DashboardView(APIView):
    def get(self, request):
        _, d = get_dataset(request)
        key, start, end = range_args(request)
        data = run(engine.dashboard, d, key, start, end)
        return Response({"dataset": {"id": str(d.public_id), "name": d.name, "is_demo": d.is_demo}, **data})


class BreakdownView(APIView):
    def get(self, request):
        _, d = get_dataset(request)
        role = request.query_params.get("dimension", "product")
        if role not in ("product", "category", "region", "customer"):
            raise ValidationError({"dimension": "Choose product, category, region or customer."})
        key, start, end = range_args(request)

        def compute():
            df = engine.build_frame(d)
            p = engine.make_period(df, key, start, end)
            rows = engine.breakdown(df, role, p["start"], p["end"], p["prev_start"], p["prev_end"], limit=50)
            if rows is None:
                raise engine.AnalyticsError(f"Map a {role} column to see this breakdown.", "missing_mapping")
            return {"period": engine.period_json(p), "dimension": role, "rows": rows}

        return Response(run(compute))


class InsightsView(APIView):
    def get(self, request):
        _, d = get_dataset(request)
        key, start, end = range_args(request)

        def compute():
            df = engine.build_frame(d)
            p = engine.make_period(df, key, start, end)
            return {"period": engine.period_json(p), "insights": insights.build_insights(df, p)}

        return Response(run(compute))


class ForecastView(APIView):
    def get(self, request):
        _, d = get_dataset(request)
        q = request.query_params
        try:
            periods = int(q.get("periods", 3))
        except ValueError:
            raise ValidationError({"periods": "Periods must be a number."})
        return Response(run(lambda: forecast.forecast(engine.build_frame(d), q.get("metric", "revenue"), periods)))


class SegmentsView(APIView):
    def get(self, request):
        _, d = get_dataset(request)
        return Response(run(lambda: ml.segments(engine.build_frame(d))))


class ChurnView(APIView):
    def get(self, request):
        _, d = get_dataset(request)
        try:
            horizon = int(request.query_params.get("horizon", 60))
        except ValueError:
            raise ValidationError({"horizon": "Horizon must be a number of days."})
        return Response(run(lambda: ml.churn(engine.build_frame(d), horizon)))


class DrilldownView(APIView):
    """Rows behind one bar of a breakdown: all revenue for one product/region/category/customer, split by another dimension and by month."""

    def get(self, request):
        _, d = get_dataset(request)
        role = request.query_params.get("dimension", "product")
        value = request.query_params.get("value", "")
        if role not in ("product", "category", "region", "customer") or not value:
            raise ValidationError({"dimension": "Choose a dimension and a value."})
        key, start, end = range_args(request)

        def compute():
            df = engine.build_frame(d)
            if role not in df:
                raise engine.AnalyticsError(f"Map a {role} column to drill down.", "missing_mapping")
            p = engine.make_period(df, key, start, end)
            sub = engine.between(df, p["start"], p["end"])
            sub = sub[sub[role].astype(str) == value]
            if sub.empty:
                raise engine.AnalyticsError("No rows for that value in this period.", "no_data")
            monthly = sub.groupby(sub["date"].dt.to_period("M"))["revenue"].sum()
            splits = {}
            for other in ("product", "category", "region", "customer"):
                if other != role and other in sub:
                    g = sub.groupby(other)["revenue"].sum().sort_values(ascending=False).head(10)
                    splits[other] = [{"name": str(k), "revenue": round(float(v), 2)} for k, v in g.items()]
            return {"period": engine.period_json(p), "dimension": role, "value": value, "revenue": round(float(sub["revenue"].sum()), 2), "rows": int(len(sub)), "monthly": [{"month": str(k), "revenue": round(float(v), 2)} for k, v in monthly.items()], "splits": splits}

        return Response(run(compute))


class AnomalyView(APIView):
    def get(self, request):
        _, d = get_dataset(request)
        metric = request.query_params.get("metric", "revenue")
        if metric not in ("revenue", "cost", "quantity"):
            raise ValidationError({"metric": "Choose revenue, cost or quantity."})
        def compute():
            df = engine.build_frame(d)
            return anomaly.detect(df, metric)

        return Response(run(compute))
