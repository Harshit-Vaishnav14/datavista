from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/", include("accounts.urls")),
    path("api/", include("datasets.urls")),
    path("api/", include("analytics.urls")),
    path("api/", include("assistant.urls")),
    path("api/", include("reports.urls")),
]
