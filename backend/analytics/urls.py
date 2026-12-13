from django.urls import path

from . import views

urlpatterns = [
    path("analytics/dashboard/", views.DashboardView.as_view()),
    path("analytics/breakdown/", views.BreakdownView.as_view()),
    path("analytics/anomalies/", views.AnomalyView.as_view()),
    path("analytics/drilldown/", views.DrilldownView.as_view()),
    path("analytics/insights/", views.InsightsView.as_view()),
    path("analytics/forecast/", views.ForecastView.as_view()),
    path("analytics/segments/", views.SegmentsView.as_view()),
    path("analytics/churn/", views.ChurnView.as_view()),
]
