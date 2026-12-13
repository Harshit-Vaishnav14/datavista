from django.urls import path

from . import views

urlpatterns = [
    path("datasets/", views.DatasetListCreateView.as_view()),
    path("datasets/imports/", views.DatasetImportsView.as_view()),
    path("datasets/<uuid:pk>/", views.DatasetDetailView.as_view()),
    path("datasets/<uuid:pk>/preview/", views.DatasetPreviewView.as_view()),
    path("datasets/<uuid:pk>/mapping/", views.DatasetMappingView.as_view()),
    path("datasets/<uuid:pk>/clean/", views.DatasetCleanView.as_view()),
    path("datasets/<uuid:pk>/versions/<int:number>/restore/", views.DatasetRestoreView.as_view()),
]
