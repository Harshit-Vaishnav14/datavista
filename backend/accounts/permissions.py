"""Role based access control and organization scoping.

Every tenant-owned query must go through `get_membership(request)` so that
the organization comes from the caller's own memberships, never from a
client-supplied id alone. The X-Org-Id header only *selects* between orgs the
user already belongs to.
"""
from rest_framework.exceptions import PermissionDenied

from .models import Membership

ROLE_PERMS = {
    "owner": {"view", "assistant", "export", "upload", "clean", "delete", "invite", "manage_members", "audit"},
    "manager": {"view", "assistant", "export", "upload", "clean", "delete", "invite"},
    "analyst": {"view", "assistant", "export", "upload", "clean"},
    "employee": {"view", "assistant"},
    "viewer": {"view"},
    # Guests work in their own temporary workspace: no team, organization or audit features.
    "guest": {"view", "assistant", "export", "upload", "clean", "delete"},
}


def role_has(role, perm):
    return perm in ROLE_PERMS.get(role, set())


def get_membership(request):
    cached = getattr(request, "_membership", None)
    if cached is not None:
        return cached
    qs = Membership.objects.select_related("organization").filter(user=request.user)
    raw = request.headers.get("X-Org-Id")
    if raw:
        try:
            org_id = int(raw)
        except ValueError:
            raise PermissionDenied("Invalid organization id.")
        membership = qs.filter(organization_id=org_id).first()
        if membership is None:
            raise PermissionDenied("You are not a member of this organization.")
    else:
        membership = qs.order_by("id").first()
        if membership is None:
            raise PermissionDenied("Create or join an organization first.")
    request._membership = membership
    return membership


def require(request, perm):
    membership = get_membership(request)
    if not role_has(membership.role, perm):
        raise PermissionDenied(f"Your role ({membership.get_role_display()}) cannot do this.")
    return membership


def is_guest_request(request):
    return bool(getattr(request.user, "is_guest", False))


def reject_guest(request):
    if is_guest_request(request):
        raise PermissionDenied("This feature needs a free account. Create one to unlock it.")
