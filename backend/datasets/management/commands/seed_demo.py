import io
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import Membership, Organization
from datasets.demo_data import generate_sales
from datasets.ingest import create_dataset


class Command(BaseCommand):
    help = "Create a clearly labelled demo workspace with synthetic sample sales data."

    def add_arguments(self, parser):
        parser.add_argument("--email", default="demo@datavista.local")
        parser.add_argument("--password", default=os.environ.get("DEMO_PASSWORD", ""))
        parser.add_argument("--write-csv", help="Also write the sample CSV to this path")

    def handle(self, *args, **opts):
        User = get_user_model()
        if opts["write_csv"]:
            generate_sales().to_csv(opts["write_csv"], index=False)
            self.stdout.write(f"Wrote {opts['write_csv']}")
        if not opts["password"]:
            raise CommandError("Pass --password or set DEMO_PASSWORD so the demo login is not a default credential.")
        user, created = User.objects.get_or_create(email=opts["email"], defaults={"full_name": "Demo User", "email_verified": True})
        if created:
            user.set_password(opts["password"])
            user.save()
        org, _ = Organization.objects.get_or_create(name="Demo Workspace (sample data)", defaults={"is_demo": True, "created_by": user})
        Membership.objects.get_or_create(user=user, organization=org, defaults={"role": "owner"})
        if org.datasets.exists():
            self.stdout.write("Demo dataset already exists.")
            return
        csv_bytes = generate_sales().to_csv(index=False).encode()
        upload = SimpleUploadedFile("demo_sales.csv", csv_bytes, content_type="text/csv")
        dataset, _ = create_dataset(org, user, io.BytesIO(csv_bytes), "demo_sales.csv", "Demo sales (synthetic sample data)", len(csv_bytes), is_demo=True)
        self.stdout.write(self.style.SUCCESS(f"Demo workspace ready. Sign in as {opts['email']}. Dataset: {dataset.name} ({dataset.row_count:,} rows)"))
