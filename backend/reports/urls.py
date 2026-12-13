from django.urls import path

from . import views

urlpatterns = [path("reports/export/", views.ReportExportView.as_view())]
