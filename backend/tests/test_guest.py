import os
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import GuestSession, Organization, User
from datasets.models import Dataset
from tests.test_api import MEDIA, ApiTestCase, known_csv, upload


class GuestTestCase(ApiTestCase):
    def guest(self):
        c = APIClient()
        r = c.post("/api/guest/start/", {}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        c.credentials(HTTP_AUTHORIZATION=f"Guest {r.data['token']}")
        c.token = r.data["token"]
        return c

    def upload(self, c, content=None, name="sales.csv"):
        return c.post("/api/datasets/", {"file": upload((name, content or known_csv())), "name": "Mine"}, format="multipart")


class GuestSessionTests(GuestTestCase):
    def test_start_returns_limits_and_no_internal_ids(self):
        c = APIClient()
        r = c.post("/api/guest/start/", {}, format="json")
        self.assertEqual(r.data["limits"]["datasets"], 2)
        self.assertEqual(r.data["limits"]["upload_mb"], 10)
        self.assertEqual(r.data["limits"]["ai_questions"], 10)
        self.assertEqual(r.data["limits"]["exports"], 3)
        self.assertNotIn("organization", r.data)
        # only the digest of the token is stored
        self.assertFalse(GuestSession.objects.filter(token_hash=r.data["token"]).exists())

    def test_me_for_guest(self):
        me = self.guest().get("/api/auth/me/").data
        self.assertTrue(me["is_guest"])
        self.assertEqual(me["email"], "")
        self.assertEqual(me["organizations"][0]["role"], "guest")

    def test_bad_token_rejected(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Guest not-a-real-token")
        self.assertEqual(c.get("/api/datasets/").status_code, 401)

    def test_guest_can_upload_analyse_and_export(self):
        c = self.guest()
        d = self.upload(c).data
        r = c.get("/api/analytics/dashboard/", {"dataset": d["id"], "range": "last_30_days"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(c.get("/api/reports/export/", {"dataset": d["id"], "format": "csv", "range": "last_30_days"}).status_code, 200)

    def test_guest_cannot_use_team_org_audit_platform(self):
        c = self.guest()
        self.assertEqual(c.get("/api/orgs/members/").status_code, 403)
        self.assertEqual(c.post("/api/orgs/", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(c.post("/api/orgs/invitations/", {"email": "a@b.co", "role": "viewer"}, format="json").status_code, 403)
        self.assertEqual(c.get("/api/audit/").status_code, 403)
        self.assertEqual(c.get("/api/platform/stats/").status_code, 403)

    def test_guest_cannot_pick_another_org_header(self):
        owner = self.signup("o@acme.test")
        c = self.guest()
        c.credentials(HTTP_AUTHORIZATION=f"Guest {c.token}", HTTP_X_ORG_ID=str(owner.org_id))
        self.assertEqual(c.get("/api/datasets/").status_code, 403)

    def test_platform_stats_exclude_guests(self):
        admin = User.objects.create_superuser(email="root@dv.test", password="Str0ng-Passw0rd!x")
        self.guest()
        a = APIClient()
        a.force_authenticate(admin)
        self.assertEqual(a.get("/api/platform/stats/").data["organizations"], 0)


class GuestLimitTests(GuestTestCase):
    def test_dataset_cap_is_two_uploads_but_samples_do_not_count(self):
        c = self.guest()
        self.assertEqual(self.upload(c).status_code, 201)
        self.assertEqual(self.upload(c).status_code, 201)
        r = self.upload(c)
        self.assertEqual(r.status_code, 403)
        self.assertIn("Guest limit", r.data["error"])
        self.assertEqual(c.post("/api/guest/samples/", {"sample": "regional"}, format="json").status_code, 201)

    def test_sample_cap(self):
        c = self.guest()
        self.assertEqual(c.post("/api/guest/samples/", {"sample": "regional"}, format="json").status_code, 201)
        self.assertEqual(c.post("/api/guest/samples/", {"sample": "regional"}, format="json").status_code, 201)
        self.assertEqual(c.post("/api/guest/samples/", {"sample": "regional"}, format="json").status_code, 403)

    @override_settings(GUEST_MAX_UPLOAD_MB=0)
    def test_size_limit(self):
        r = self.upload(self.guest())
        self.assertEqual(r.status_code, 400)
        self.assertIn("limited to", r.data["error"])

    @override_settings(GUEST_MAX_AI_QUESTIONS=2)
    def test_ai_question_limit(self):
        c = self.guest()
        ds = self.upload(c).data
        for _ in range(2):
            r = c.post("/api/assistant/ask/", {"dataset": ds["id"], "question": "What is my total revenue?"}, format="json")
            self.assertEqual(r.status_code, 200, r.content)
        r = c.post("/api/assistant/ask/", {"dataset": ds["id"], "question": "What is my total revenue?"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(c.get("/api/guest/session/").data["usage"]["ai_questions"], 2)

    @override_settings(GUEST_MAX_EXPORTS=1)
    def test_export_limit(self):
        c = self.guest()
        ds = self.upload(c).data
        q = {"dataset": ds["id"], "format": "csv", "range": "last_30_days"}
        self.assertEqual(c.get("/api/reports/export/", q).status_code, 200)
        self.assertEqual(c.get("/api/reports/export/", q).status_code, 403)


class GuestIsolationTests(GuestTestCase):
    def test_guests_and_users_cannot_see_each_other(self):
        a, b = self.guest(), self.guest()
        user = self.signup("u@acme.test")
        da = self.upload(a).data
        du = self.put_dataset(user)
        self.assertEqual(b.get("/api/datasets/").data, [])
        self.assertEqual(b.get(f"/api/datasets/{da['id']}/").status_code, 404)
        self.assertEqual(b.get("/api/analytics/dashboard/", {"dataset": da["id"]}).status_code, 404)
        self.assertEqual(b.post("/api/assistant/ask/", {"dataset": da["id"], "question": "total revenue"}, format="json").status_code, 400)
        self.assertEqual(a.get(f"/api/datasets/{du['id']}/").status_code, 404)
        self.assertEqual(user.get(f"/api/datasets/{da['id']}/").status_code, 404)
        self.assertEqual(b.get("/api/reports/export/", {"dataset": da["id"], "format": "csv"}).status_code, 400)

    def test_ids_are_uuids_not_row_numbers(self):
        d = self.upload(self.guest()).data
        self.assertEqual(len(d["id"]), 36)
        self.assertEqual(self.guest().get("/api/datasets/1/").status_code, 404)

    def test_guest_files_are_under_guest_tmp_and_not_served(self):
        c = self.guest()
        self.upload(c)
        v = Dataset.objects.get().current_version
        self.assertTrue(v.file.name.startswith("guest_tmp/"))
        self.assertEqual(APIClient().get("/media/" + v.file.name).status_code, 404)


class GuestExpiryTests(GuestTestCase):
    def test_expired_token_rejected_and_cleanup_removes_everything(self):
        c = self.guest()
        self.upload(c)
        s = GuestSession.objects.get()
        files_root = Path(MEDIA) / "guest_tmp" / f"org_{s.organization_id}"
        self.assertTrue(files_root.exists())
        GuestSession.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(c.get("/api/datasets/").status_code, 401)
        call_command("cleanup_guests")
        self.assertEqual(GuestSession.objects.count(), 0)
        self.assertEqual(Dataset.objects.count(), 0)
        self.assertEqual(User.objects.filter(is_guest=True).count(), 0)
        self.assertEqual(Organization.objects.filter(is_guest=True).count(), 0)
        self.assertFalse(files_root.exists())

    def test_cleanup_keeps_active_sessions(self):
        self.guest()
        call_command("cleanup_guests")
        self.assertEqual(GuestSession.objects.count(), 1)

    def test_end_session_deletes_data(self):
        c = self.guest()
        self.upload(c)
        self.assertEqual(c.delete("/api/guest/session/").status_code, 204)
        self.assertEqual(Dataset.objects.count(), 0)


class GuestMigrationTests(GuestTestCase):
    def test_migrate_moves_datasets_to_account(self):
        g = self.guest()
        d = self.upload(g).data
        g.post("/api/guest/samples/", {"sample": "regional"}, format="json")
        user = self.signup("m@acme.test")
        user.credentials(HTTP_AUTHORIZATION=user._credentials["HTTP_AUTHORIZATION"], HTTP_X_ORG_ID=str(user.org_id), HTTP_X_GUEST_TOKEN=g.token)
        r = user.post("/api/guest/migrate/", {}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["moved"], 1)  # samples stay behind
        moved = user.get(f"/api/datasets/{d['id']}/")
        self.assertEqual(moved.status_code, 200)
        self.assertEqual(user.get("/api/analytics/dashboard/", {"dataset": d["id"], "range": "last_30_days"}).status_code, 200)
        ds = Dataset.objects.get(public_id=d["id"])
        self.assertTrue(ds.current_version.file.name.startswith("datasets/"))
        self.assertTrue(Path(ds.current_version.file.path).exists())
        self.assertEqual(GuestSession.objects.count(), 0)
        self.assertEqual(g.get("/api/datasets/").status_code, 401)  # guest session is gone

    def test_migrate_needs_valid_token(self):
        user = self.signup("m2@acme.test")
        user.credentials(HTTP_AUTHORIZATION=user._credentials["HTTP_AUTHORIZATION"], HTTP_X_ORG_ID=str(user.org_id), HTTP_X_GUEST_TOKEN="nope")
        self.assertEqual(user.post("/api/guest/migrate/", {}, format="json").status_code, 400)

    def test_migrate_refuses_expired_session(self):
        g = self.guest()
        self.upload(g)
        GuestSession.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        user = self.signup("m3@acme.test")
        user.credentials(HTTP_AUTHORIZATION=user._credentials["HTTP_AUTHORIZATION"], HTTP_X_ORG_ID=str(user.org_id), HTTP_X_GUEST_TOKEN=g.token)
        self.assertEqual(user.post("/api/guest/migrate/", {}, format="json").status_code, 400)

    def test_guest_cannot_migrate_into_another_guest(self):
        a, b = self.guest(), self.guest()
        self.upload(a)
        b.credentials(HTTP_AUTHORIZATION=f"Guest {b.token}", HTTP_X_GUEST_TOKEN=a.token)
        self.assertEqual(b.post("/api/guest/migrate/", {}, format="json").status_code, 403)
        self.assertEqual(Dataset.objects.count(), 1)
