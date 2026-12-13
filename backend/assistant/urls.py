from django.urls import path

from . import views

urlpatterns = [
    path("assistant/ask/", views.AskView.as_view()),
    path("assistant/examples/", views.ExamplesView.as_view()),
    path("assistant/conversations/", views.ConversationListView.as_view()),
    path("assistant/conversations/<int:pk>/", views.ConversationDetailView.as_view()),
]
