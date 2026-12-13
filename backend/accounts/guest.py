"""Guest mode: use DataVista without an account.

A guest is a real but throw-away User with a private, temporary Organization, so every existing
organization-scoped query keeps working unchanged and nothing is ever shared between guests.
The browser holds a random token; only its SHA-256 digest is stored. Limits are enforced here and
in the dataset/assistant/report views, never in the frontend.
"""
import io
import secrets
import shutil
from datetime import timedelta
from pathlib import Path

import pandas as pd
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .audit import client_ip
from .guest_auth import hash_token, resolve_session
from .models import GuestSession, Membership, Organization, User

class GuestLimitReached(APIException):
    status_code = 403
    default_code = "guest_limit"
    default_detail = "Guest limit reached. Create a free account to continue."


def limits():
    return {
        "datasets": settings.GUEST_MAX_DATASETS,
        "samples": settings.GUEST_MAX_SAMPLES,
        "upload_mb": settings.GUEST_MAX_UPLOAD_MB,
        "ai_questions": settings.GUEST_MAX_AI_QUESTIONS,
        "exports": settings.GUEST_MAX_EXPORTS,
        "ttl_hours": settings.GUEST_TTL_HOURS,
    }


def usage(session):
    from datasets.models import Dataset

    ds = Dataset.objects.filter(organization=session.organization)
    return {
        "datasets": ds.filter(is_demo=False).count(),
        "samples": ds.filter(is_demo=True).count(),
        "ai_questions": session.ai_questions,
        "exports": session.exports,
    }


def session_payload(session):
    return {"session_id": str(session.public_id), "expires_at": session.expires_at, "limits": limits(), "usage": usage(session)}


def current_session(request):
    s = getattr(request, "auth", None)
    return s if isinstance(s, GuestSession) else None


def consume(request, field, maximum, what):
    """Atomically use one unit of a guest quota. Registered users are not limited here."""
    session = current_session(request)
    if session is None:
        return
    updated = GuestSession.objects.filter(pk=session.pk, **{f"{field}__lt": maximum}).update(**{field: F(field) + 1})
    if not updated:
        raise GuestLimitReached(f"Guest limit reached: {maximum} {what} per session. Create a free account to continue.")


def purge_session(session):
    """Delete the guest's files, then the user and organization (which cascades to every row)."""
    org_id = session.organization_id
    root = Path(settings.MEDIA_ROOT) / "guest_tmp" / f"org_{org_id}"
    shutil.rmtree(root, ignore_errors=True)
    user, org = session.user, session.organization
    session.delete()
    org.delete()
    user.delete()


def purge_expired():
    n = 0
    for s in GuestSession.objects.select_related("user", "organization").filter(expires_at__lte=timezone.now()):
        purge_session(s)
        n += 1
    return n


def _sample_regional():
    import numpy as np

    rng = np.random.default_rng(5)
    days = pd.date_range("2026-01-01", "2026-09-30", freq="D")
    rows = []
    regions = {"North": 1.2, "South": 0.9, "East": 1.0, "West": 0.7}
    for d in days:
        for region, w in regions.items():
            units = int(rng.poisson(8 * w * (1 + 0.004 * (d - days[0]).days)))
            price = 120.0
            rows.append({"Date": d.strftime("%Y-%m-%d"), "Region": region, "Units": units, "Revenue": round(units * price, 2), "Cost": round(units * price * 0.62, 2)})
    return pd.DataFrame(rows)


SAMPLES = {
    "retail": ("Sample: Retail sales", lambda: __import__("datasets.demo_data", fromlist=["x"]).generate_sales(messy=False)),
    "regional": ("Sample: Regional company", _sample_regional),
}


class GuestStartView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "guest_start"

    def post(self, request):
        purge_expired()
        raw = secrets.token_urlsafe(32)
        with transaction.atomic():
            ident = secrets.token_hex(8)
            user = User(email=f"guest-{ident}@guest.invalid", full_name="Guest", is_guest=True)
            user.set_unusable_password()
            user.save()
            org = Organization.objects.create(name=f"Guest workspace {ident[:6]}", is_guest=True, created_by=user)
            Membership.objects.create(user=user, organization=org, role="guest")
            session = GuestSession.objects.create(
                token_hash=hash_token(raw),
                user=user,
                organization=org,
                expires_at=timezone.now() + timedelta(hours=settings.GUEST_TTL_HOURS),
                ip=client_ip(request),
            )
        body = session_payload(session)
        body["token"] = raw
        return Response(body, status=status.HTTP_201_CREATED)


class GuestSessionView(APIView):
    def get(self, request):
        session = current_session(request)
        if session is None:
            raise PermissionDenied("Not a guest session.")
        return Response(session_payload(session))

    def delete(self, request):
        session = current_session(request)
        if session is None:
            raise PermissionDenied("Not a guest session.")
        purge_session(session)
        return Response(status=status.HTTP_204_NO_CONTENT)


class GuestSamplesView(APIView):
    def get(self, request):
        return Response([{"key": k, "name": v[0]} for k, v in SAMPLES.items()])

    def post(self, request):
        session = current_session(request)
        if session is None:
            raise PermissionDenied("Sample datasets are created in guest sessions. Signed-in users upload their own data.")
        key = request.data.get("sample")
        if key not in SAMPLES:
            raise ValidationError({"sample": "Unknown sample."})
        from datasets.ingest import create_dataset
        from datasets.models import Dataset
        from datasets.views import dataset_detail

        if Dataset.objects.filter(organization=session.organization, is_demo=True).count() >= settings.GUEST_MAX_SAMPLES:
            raise GuestLimitReached(f"Guest limit reached: {settings.GUEST_MAX_SAMPLES} sample datasets per session.")
        name, make = SAMPLES[key]
        data = make().to_csv(index=False).encode()
        dataset, _ = create_dataset(session.organization, request.user, io.BytesIO(data), f"{key}.csv", name, len(data), is_demo=True)
        return Response(dataset_detail(dataset), status=status.HTTP_201_CREATED)


class GuestMigrateView(APIView):
    """A signed-in (non-guest) user claims the datasets of a guest session.

    Ownership proof is the guest token itself, sent in X-Guest-Token; the caller must be a registered user.
    """

    def post(self, request):
        if request.user.is_guest:
            raise PermissionDenied("Create an account first, then move your guest data.")
        raw = request.META.get("HTTP_X_GUEST_TOKEN", "")
        session = resolve_session(raw) if raw else None
        if session is None:
            raise ValidationError({"error": "This guest session is invalid or has expired, so its data can no longer be moved."})
        target_m = Membership.objects.filter(user=request.user).exclude(role="guest").select_related("organization").order_by("id").first()
        org_id = request.headers.get("X-Org-Id")
        if org_id:
            target_m = Membership.objects.filter(user=request.user, organization_id=org_id).select_related("organization").first()
        if target_m is None or target_m.role not in ("owner", "manager", "analyst"):
            raise PermissionDenied("You need upload permission in the destination organization.")
        from datasets.models import DataImport, Dataset

        moved = 0
        for ds in Dataset.objects.filter(organization=session.organization, is_demo=False):
            _move_dataset(ds, target_m.organization)
            moved += 1
        DataImport.objects.filter(organization=session.organization).update(organization=target_m.organization)
        purge_session(session)
        return Response({"moved": moved, "organization": target_m.organization_id})


def _move_dataset(ds, new_org):
    root = Path(settings.MEDIA_ROOT)
    for v in ds.versions.all():
        for field in ("file", "original_file"):
            f = getattr(v, field)
            if not f:
                continue
            old = Path(f.path)
            new_name = f.name.replace("guest_tmp/", "datasets/", 1).replace(f"org_{ds.organization_id}/", f"org_{new_org.id}/", 1)
            dest = root / new_name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if old.exists():
                shutil.move(str(old), str(dest))
            setattr(v, field, new_name)
        v.save()
    ds.organization = new_org
    ds.save(update_fields=["organization"])
