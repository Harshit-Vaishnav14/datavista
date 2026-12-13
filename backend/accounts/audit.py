from .models import AuditLog


def client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def audit(request, action, organization=None, user=None, target="", detail=None):
    if user is None and request is not None and getattr(request, "user", None) and request.user.is_authenticated:
        user = request.user
    AuditLog.objects.create(
        organization=organization,
        user=user,
        action=action,
        target=str(target)[:200],
        detail=detail or {},
        ip=client_ip(request),
    )
