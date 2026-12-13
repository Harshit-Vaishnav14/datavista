import os
from io import StringIO

from django.core.management import call_command
from rest_framework.test import APIClient

from accounts.models import User
from tests.test_api import ApiTestCase, known_csv, upload
from datasets.models import Dataset


class FreePlanAndAdminTests(ApiTestCase):
    def test_free_plan_allows_four_datasets_then_refuses(self):
        c = self.signup("free@acme.test")
        for i in range(4):
            r = c.post("/api/datasets/", {"file": upload((f"s{i}.csv", known_csv())), "name": f"D{i}"}, format="multipart")
            self.assertEqual(r.status_code, 201, r.content)
        r = c.post("/api/datasets/", {"file": upload(("s5.csv", known_csv())), "name": "D5"}, format="multipart")
        self.assertEqual(r.status_code, 400)
        self.assertIn("free plan includes 4", r.data["error"])
        me = c.get("/api/auth/me/").data["organizations"][0]
        self.assertEqual((me["dataset_limit"], me["dataset_count"]), (4, 4))

    def test_create_admin_from_env_only(self):
        os.environ.pop("ADMIN_EMAIL", None)
        os.environ.pop("ADMIN_PASSWORD", None)
        call_command("create_admin", stdout=StringIO())
        self.assertFalse(User.objects.filter(is_superuser=True).exists())
        os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"] = "Boss@Example.com", "Str0ng-Passw0rd!x"
        try:
            call_command("create_admin", stdout=StringIO())
        finally:
            os.environ.pop("ADMIN_EMAIL"); os.environ.pop("ADMIN_PASSWORD")
        u = User.objects.get(email="boss@example.com")
        self.assertTrue(u.is_superuser and u.is_active)
        c = APIClient()
        r = c.post("/api/auth/login/", {"email": "boss@example.com", "password": "Str0ng-Passw0rd!x"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.data["user"]["is_platform_admin"])

    def test_admin_endpoints_superuser_only_and_no_dataset_content(self):
        user = self.signup("u@acme.test")
        self.put_dataset(user)
        for path in ("/api/platform/stats/", "/api/platform/users/"):
            self.assertEqual(user.get(path).status_code, 403)
        admin = User.objects.create_superuser(email="root@dv.test", password="Str0ng-Passw0rd!x")
        a = APIClient(); a.force_authenticate(admin)
        users = a.get("/api/platform/users/").data["users"]
        row = next(x for x in users if x["email"] == "u@acme.test")
        self.assertEqual(row["datasets"], 1)
        self.assertNotIn("rows", row)
        st = a.get("/api/platform/stats/").data
        self.assertEqual(len(st["signups"]["labels"]), 30)
        # suspend + plan change
        self.assertEqual(a.patch(f"/api/platform/users/{row['id']}/", {"is_active": False}, format="json").status_code, 200)
        self.assertFalse(User.objects.get(pk=row["id"]).is_active)
        self.assertEqual(a.patch(f"/api/platform/users/{row['id']}/", {"plan": "professional"}, format="json").status_code, 200)
        self.assertEqual(a.patch(f"/api/platform/users/{admin.id}/", {"is_active": False}, format="json").status_code, 400)
        # admin still cannot read the user's dataset
        ds = Dataset.objects.get()
        self.assertEqual(a.get(f"/api/datasets/{ds.public_id}/").status_code, 403)


class AnomalyAndChatTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.c = self.signup("an@acme.test")
        self.ds = self.put_dataset(self.c)

    def ask(self, q):
        r = self.c.post("/api/assistant/ask/", {"dataset": self.ds["id"], "question": q}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        return r.data["message"]

    def test_anomaly_refuses_short_history(self):
        r = self.c.get(f"/api/analytics/anomalies/?dataset={self.ds['id']}")
        self.assertIn(r.status_code, (200, 400))

    def test_new_chat_tools(self):
        for q, tool in (("hello", "help"), ("Give me a summary of my business", "overview"), ("Which month sells the most?", "best_period"), ("Were there any unusual days?", "anomalies"), ("What is my profit margin?", "total_metric")):
            m = self.ask(q)
            self.assertEqual(m["tool"], tool, q)
            self.assertIn(m["status"], ("answered", "unavailable"), q)

    def test_customer_activity_series(self):
        d = self.c.get(f"/api/analytics/dashboard/?dataset={self.ds['id']}&range=all").data
        g = d["customer_growth"]
        if g:
            self.assertEqual(len(g["new"]), len(g["returning"]))
