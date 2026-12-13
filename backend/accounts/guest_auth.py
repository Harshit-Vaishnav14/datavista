"""Authentication for guest sessions. Kept free of DRF view imports so settings can load it safely."""
import hashlib

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

KEYWORD = b"guest"


def hash_token(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


class GuestAuthentication(BaseAuthentication):
    """`Authorization: Guest <token>`. Expired or unknown tokens are rejected (401)."""

    def authenticate_header(self, request):
        return "Guest"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != KEYWORD:
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Invalid guest session.")
        session = resolve_session(parts[1].decode("latin-1"))
        if session is None:
            raise AuthenticationFailed("Your guest session has expired. Start a new one or sign in.")
        return session.user, session


def resolve_session(raw):
    from .models import GuestSession

    session = GuestSession.objects.select_related("user", "organization").filter(token_hash=hash_token(raw)).first()
    if session is None:
        return None
    if session.expires_at <= timezone.now():
        return None
    return session


