from django.urls import path

from . import guest, views

urlpatterns = [
    path("auth/register/", views.RegisterView.as_view()),
    path("auth/login/", views.LoginView.as_view()),
    path("auth/logout/", views.LogoutView.as_view()),
    path("auth/me/", views.MeView.as_view()),
    path("auth/verify-email/", views.VerifyEmailView.as_view()),
    path("auth/password-reset/", views.PasswordResetRequestView.as_view()),
    path("auth/password-reset/confirm/", views.PasswordResetConfirmView.as_view()),
    path("orgs/", views.OrganizationListCreateView.as_view()),
    path("orgs/members/", views.MemberListView.as_view()),
    path("orgs/members/<int:pk>/", views.MemberDetailView.as_view()),
    path("orgs/invitations/", views.InvitationCreateView.as_view()),
    path("invitations/accept/", views.InvitationAcceptView.as_view()),
    path("audit/", views.AuditLogView.as_view()),
    path("guest/start/", guest.GuestStartView.as_view()),
    path("guest/session/", guest.GuestSessionView.as_view()),
    path("guest/samples/", guest.GuestSamplesView.as_view()),
    path("guest/migrate/", guest.GuestMigrateView.as_view()),
    path("platform/stats/", views.PlatformStatsView.as_view()),
    path("platform/users/", views.PlatformUsersView.as_view()),
    path("platform/users/<int:pk>/", views.PlatformUserDetailView.as_view()),
]
