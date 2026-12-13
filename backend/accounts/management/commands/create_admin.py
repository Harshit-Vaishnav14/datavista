import os

from django.core.management.base import BaseCommand

from accounts.models import Membership, Organization, User


class Command(BaseCommand):
    help = "Create or update the platform administrator from ADMIN_EMAIL and ADMIN_PASSWORD (environment variables only; nothing is hardcoded)."

    def handle(self, *args, **options):
        email, password = os.environ.get("ADMIN_EMAIL", "").strip().lower(), os.environ.get("ADMIN_PASSWORD", "")
        if not email or not password:
            self.stdout.write("ADMIN_EMAIL / ADMIN_PASSWORD not set; skipping admin creation.")
            return
        user, created = User.objects.get_or_create(email=email, defaults={"full_name": "Platform Admin", "email_verified": True})
        user.is_staff = user.is_superuser = user.is_active = True
        user.email_verified = True
        user.set_password(password)
        user.save()
        if not user.memberships.exists():
            org = Organization.objects.create(name="DataVista Admin", plan="enterprise", created_by=user)
            Membership.objects.create(user=user, organization=org, role="owner")
        self.stdout.write(f"{'Created' if created else 'Updated'} platform administrator {email}.")
