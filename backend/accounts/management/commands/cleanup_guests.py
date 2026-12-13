from django.core.management.base import BaseCommand

from accounts.guest import purge_expired


class Command(BaseCommand):
    help = "Delete expired guest sessions together with their temporary datasets and files."

    def handle(self, *args, **options):
        self.stdout.write(f"Removed {purge_expired()} expired guest session(s).")
