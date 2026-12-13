from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from django.shortcuts import get_object_or_404
from datasets.models import Dataset

from .audit import audit
from .models import AuditLog, Invitation, Membership, Organization
from .permissions import ROLE_PERMS, get_membership, reject_guest, require

User = get_user_model()
ROLE_KEYS = [r[0] for r in Membership.ROLES if r[0] != "guest"]


def user_payload(user, request=None):
    if user.is_guest:
        from .guest import current_session, limits, usage

        s = getattr(user, "guest_session", None)
        return {
            "id": 0,
            "email": "",
            "full_name": "Guest",
            "email_verified": False,
            "is_platform_admin": False,
            "is_guest": True,
            "guest": {"expires_at": s.expires_at, "limits": limits(), "usage": usage(s)} if s else None,
            "organizations": [
                {"id": 0, "name": "Guest workspace", "slug": "guest", "plan": "guest", "is_demo": False, "role": "guest", "role_label": "Guest", "permissions": sorted(ROLE_PERMS["guest"])}
            ],
        }
    memberships = Membership.objects.select_related("organization").filter(user=user).order_by("id")
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "email_verified": user.email_verified,
        "is_platform_admin": user.is_superuser,
        "is_guest": False,
        "organizations": [
            {
                "id": m.organization_id,
                "name": m.organization.name,
                "slug": m.organization.slug,
                "plan": m.organization.plan,
                "dataset_limit": settings.FREE_MAX_DATASETS if m.organization.plan == "free" and not m.organization.is_demo else None,
                "dataset_count": Dataset.objects.filter(organization=m.organization, is_demo=False).count(),
                "is_demo": m.organization.is_demo,
                "role": m.role,
                "role_label": m.get_role_display(),
                "permissions": sorted(ROLE_PERMS.get(m.role, set())),
            }
            for m in memberships
        ],
    }


def _clean_email(value):
    email = (value or "").strip().lower()
    try:
        validate_email(email)
    except DjangoValidationError:
        raise ValidationError({"email": "Enter a valid email address."})
    return email


def _send_verification(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f"{settings.FRONTEND_URL}/verify-email?uid={uid}&token={token}"
    send_mail("Verify your DataVista email", f"Welcome to DataVista.\n\nVerify your email: {link}\n", settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)


class AuthThrottled(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
    permission_classes = [AllowAny]
    authentication_classes = []


class RegisterView(AuthThrottled):
    @transaction.atomic
    def post(self, request):
        d = request.data
        email = _clean_email(d.get("email"))
        password = d.get("password") or ""
        org_name = (d.get("organization_name") or "").strip()
        if not org_name:
            raise ValidationError({"organization_name": "Enter your company name."})
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError({"email": "An account with this email already exists."})
        try:
            validate_password(password, user=User(email=email))
        except DjangoValidationError as exc:
            raise ValidationError({"password": list(exc.messages)})
        user = User.objects.create_user(email=email, password=password, full_name=(d.get("full_name") or "").strip()[:150])
        org = Organization.objects.create(name=org_name[:150], created_by=user)
        Membership.objects.create(user=user, organization=org, role="owner")
        audit(request, "user.register", organization=org, user=user, target=email)
        _send_verification(user)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "user": user_payload(user)}, status=status.HTTP_201_CREATED)


class LoginView(AuthThrottled):
    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        user = authenticate(request, username=email, password=request.data.get("password") or "")
        if user is None or not user.is_active:
            audit(request, "user.login_failed", target=email)
            raise ValidationError({"error": "Invalid email or password."})
        token, _ = Token.objects.get_or_create(user=user)
        first = Membership.objects.select_related("organization").filter(user=user).order_by("id").first()
        audit(request, "user.login", user=user, organization=first.organization if first else None)
        return Response({"token": token.key, "user": user_payload(user)})


class LogoutView(APIView):
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        audit(request, "user.logout")
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(user_payload(request.user))

    def patch(self, request):
        name = request.data.get("full_name")
        if name is not None:
            request.user.full_name = str(name).strip()[:150]
            request.user.save(update_fields=["full_name"])
        return Response(user_payload(request.user))


class VerifyEmailView(AuthThrottled):
    def post(self, request):
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(request.data.get("uid", ""))))
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            raise ValidationError({"error": "This verification link is not valid."})
        if not default_token_generator.check_token(user, request.data.get("token", "")):
            raise ValidationError({"error": "This verification link is invalid or expired."})
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        return Response({"verified": True})


class PasswordResetRequestView(AuthThrottled):
    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
            send_mail("Reset your DataVista password", f"Reset your password: {link}\n\nIgnore this email if it was not you.", settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
            audit(request, "user.password_reset_requested", user=user)
        # Same answer whether or not the account exists, so emails cannot be probed.
        return Response({"detail": "If that email has an account, a reset link is on its way."})


class PasswordResetConfirmView(AuthThrottled):
    def post(self, request):
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(request.data.get("uid", ""))))
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            raise ValidationError({"error": "This reset link is not valid."})
        if not default_token_generator.check_token(user, request.data.get("token", "")):
            raise ValidationError({"error": "This reset link is invalid or expired."})
        password = request.data.get("password") or ""
        try:
            validate_password(password, user=user)
        except DjangoValidationError as exc:
            raise ValidationError({"password": list(exc.messages)})
        user.set_password(password)
        user.save()
        Token.objects.filter(user=user).delete()
        audit(request, "user.password_reset", user=user)
        return Response({"detail": "Password updated. Please sign in."})


class OrganizationListCreateView(APIView):
    def get(self, request):
        return Response(user_payload(request.user)["organizations"])

    @transaction.atomic
    def post(self, request):
        name = (request.data.get("name") or "").strip()
        if not name:
            raise ValidationError({"name": "Enter an organization name."})
        reject_guest(request)
        org = Organization.objects.create(name=name[:150], created_by=request.user)
        Membership.objects.create(user=request.user, organization=org, role="owner")
        audit(request, "org.create", organization=org, target=org.name)
        return Response(user_payload(request.user)["organizations"], status=status.HTTP_201_CREATED)


def _owner_count(org):
    return Membership.objects.filter(organization=org, role="owner").count()


class MemberListView(APIView):
    def get(self, request):
        reject_guest(request)
        m = get_membership(request)
        rows = Membership.objects.select_related("user").filter(organization=m.organization).order_by("id")
        invites = Invitation.objects.filter(organization=m.organization, accepted_at__isnull=True).order_by("-created_at")
        return Response(
            {
                "members": [
                    {"id": r.id, "email": r.user.email, "full_name": r.user.full_name, "role": r.role, "role_label": r.get_role_display(), "joined": r.created_at}
                    for r in rows
                ],
                "invitations": [{"id": i.id, "email": i.email, "role": i.role, "created_at": i.created_at} for i in invites],
                "roles": [{"key": k, "label": label} for k, label in Membership.ROLES],
            }
        )


class MemberDetailView(APIView):
    def patch(self, request, pk):
        owner = require(request, "manage_members")
        target = Membership.objects.filter(organization=owner.organization, pk=pk).first()
        if target is None:
            raise ValidationError({"error": "Member not found."})
        role = request.data.get("role")
        if role not in ROLE_KEYS:
            raise ValidationError({"role": "Choose a valid role."})
        if target.role == "owner" and role != "owner" and _owner_count(owner.organization) <= 1:
            raise ValidationError({"error": "An organization needs at least one owner."})
        target.role = role
        target.save(update_fields=["role"])
        audit(request, "member.role_changed", organization=owner.organization, target=target.user.email, detail={"role": role})
        return Response({"id": target.id, "role": target.role})

    def delete(self, request, pk):
        owner = require(request, "manage_members")
        target = Membership.objects.filter(organization=owner.organization, pk=pk).first()
        if target is None:
            raise ValidationError({"error": "Member not found."})
        if target.role == "owner" and _owner_count(owner.organization) <= 1:
            raise ValidationError({"error": "An organization needs at least one owner."})
        email = target.user.email
        target.delete()
        audit(request, "member.removed", organization=owner.organization, target=email)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationCreateView(APIView):
    def post(self, request):
        m = require(request, "invite")
        email = _clean_email(request.data.get("email"))
        role = request.data.get("role", "viewer")
        if role not in ROLE_KEYS:
            raise ValidationError({"role": "Choose a valid role."})
        if role == "owner" and m.role != "owner":
            raise PermissionDenied("Only an owner can invite another owner.")
        if Membership.objects.filter(organization=m.organization, user__email__iexact=email).exists():
            raise ValidationError({"email": "This person is already a member."})
        inv = Invitation.objects.create(organization=m.organization, email=email, role=role, invited_by=request.user)
        link = f"{settings.FRONTEND_URL}/accept-invite?token={inv.token}"
        send_mail(
            f"You're invited to {m.organization.name} on DataVista",
            f"{request.user.full_name or request.user.email} invited you to join {m.organization.name} as {inv.get_role_display()}.\n\nAccept: {link}\n",
            settings.DEFAULT_FROM_EMAIL,
            [email],
            fail_silently=True,
        )
        audit(request, "member.invited", organization=m.organization, target=email, detail={"role": role})
        body = {"id": inv.id, "email": email, "role": role}
        if settings.DEBUG:
            body["accept_token"] = str(inv.token)  # convenience for local development only
        return Response(body, status=status.HTTP_201_CREATED)


class InvitationAcceptView(APIView):
    @transaction.atomic
    def post(self, request):
        inv = Invitation.objects.select_related("organization").filter(token=request.data.get("token"), accepted_at__isnull=True).first()
        if inv is None:
            raise ValidationError({"error": "This invitation is invalid or was already used."})
        if inv.email.lower() != request.user.email.lower():
            raise PermissionDenied("This invitation was sent to a different email address.")
        Membership.objects.get_or_create(user=request.user, organization=inv.organization, defaults={"role": inv.role})
        inv.accepted_at = timezone.now()
        inv.save(update_fields=["accepted_at"])
        audit(request, "member.joined", organization=inv.organization, target=request.user.email)
        return Response(user_payload(request.user))


class AuditLogView(APIView):
    def get(self, request):
        m = require(request, "audit")
        rows = AuditLog.objects.select_related("user").filter(organization=m.organization)[:200]
        return Response(
            [
                {"id": r.id, "action": r.action, "target": r.target, "user": r.user.email if r.user else None, "ip": r.ip, "created_at": r.created_at, "detail": r.detail}
                for r in rows
            ]
        )


def _admin_only(request):
    if not request.user.is_superuser or request.user.is_guest:
        raise PermissionDenied("Platform administrators only.")


class PlatformStatsView(APIView):
    """Counts only. Platform admins never get access to company datasets through this API."""

    def get(self, request):
        _admin_only(request)
        from datetime import timedelta

        from django.db.models import Count
        from django.db.models.functions import TruncDate
        from django.utils import timezone

        from .models import GuestSession

        since = timezone.now() - timedelta(days=30)
        daily = {r["d"].isoformat(): r["n"] for r in User.objects.filter(is_guest=False, date_joined__gte=since).annotate(d=TruncDate("date_joined")).values("d").annotate(n=Count("id"))}
        days = [(since + timedelta(days=i + 1)).date().isoformat() for i in range(30)]
        return Response(
            {
                "organizations": Organization.objects.filter(is_guest=False).count(),
                "users": User.objects.filter(is_guest=False).count(),
                "datasets": Dataset.objects.filter(organization__is_guest=False).count(),
                "plans": {p: Organization.objects.filter(plan=p, is_guest=False).count() for p, _ in Organization.PLANS},
                "active_guests": GuestSession.objects.filter(expires_at__gt=timezone.now()).count(),
                "guest_datasets": Dataset.objects.filter(organization__is_guest=True).count(),
                "signups": {"labels": days, "values": [daily.get(d, 0) for d in days]},
            }
        )


class PlatformUsersView(APIView):
    """Account list for support: who signed up and how much they use. Never exposes dataset contents."""

    def get(self, request):
        _admin_only(request)
        from django.db.models import Count, Q

        q = request.query_params.get("q", "").strip()
        users = User.objects.filter(is_guest=False)
        if q:
            users = users.filter(Q(email__icontains=q) | Q(full_name__icontains=q))
        users = users.annotate(n_datasets=Count("memberships__organization__datasets", filter=Q(memberships__role="owner", memberships__organization__datasets__is_demo=False), distinct=True)).order_by("-date_joined")[:200]
        out = []
        for u in users:
            m = u.memberships.select_related("organization").filter(role="owner").first()
            out.append({"id": u.id, "email": u.email, "full_name": u.full_name, "joined": u.date_joined, "last_login": u.last_login, "is_active": u.is_active, "is_admin": u.is_superuser, "plan": m.organization.plan if m else None, "organization": m.organization.name if m else None, "datasets": u.n_datasets})
        return Response({"users": out})


class PlatformUserDetailView(APIView):
    def patch(self, request, pk):
        _admin_only(request)
        user = get_object_or_404(User, pk=pk, is_guest=False)
        if user.pk == request.user.pk:
            raise ValidationError({"error": "You cannot change your own account here."})
        if "is_active" in request.data:
            user.is_active = bool(request.data["is_active"])
            user.save(update_fields=["is_active"])
        plan = request.data.get("plan")
        if plan:
            if plan not in dict(Organization.PLANS):
                raise ValidationError({"plan": "Unknown plan."})
            Organization.objects.filter(memberships__user=user, memberships__role="owner", is_guest=False).update(plan=plan)
        return Response({"ok": True})
