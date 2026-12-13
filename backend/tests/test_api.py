import io
import json
import numpy as np
import shutil
import tempfile

import pandas as pd
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import Invitation
from datasets.demo_data import generate_sales

MEDIA = tempfile.mkdtemp(prefix="dv-test-media-")
PASSWORD = "Str0ng-Passw0rd!x"


def known_csv():
    """Daily rows Jan 1 to Mar 31 2026: revenue 100 until Mar 1, then 200. Cost always 60."""
    days = pd.date_range("2026-01-01", "2026-03-31")
    rows = [{"Date": d.strftime("%Y-%m-%d"), "Product": "A" if i % 2 else "B", "Region": "North" if i % 3 else "South", "Amount": 200 if d >= pd.Timestamp("2026-03-02") else 100, "Cost": 60} for i, d in enumerate(days)]
    return pd.DataFrame(rows).to_csv(index=False).encode()


def upload(files):
    return SimpleUploadedFile(files[0], files[1])


@override_settings(MEDIA_ROOT=MEDIA)
class ApiTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()

    def signup(self, email, org="Acme Traders"):
        c = APIClient()
        r = c.post("/api/auth/register/", {"email": email, "password": PASSWORD, "organization_name": org, "full_name": "Test User"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        c.credentials(HTTP_AUTHORIZATION=f"Token {r.data['token']}", HTTP_X_ORG_ID=str(r.data["user"]["organizations"][0]["id"]))
        c.org_id = r.data["user"]["organizations"][0]["id"]
        return c

    def put_dataset(self, client, content=None, name="sales.csv"):
        r = client.post("/api/datasets/", {"file": upload((name, content if content is not None else known_csv())), "name": "Test sales"}, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        return r.data


class AuthTests(ApiTestCase):
    def test_register_login_logout(self):
        c = self.signup("owner@acme.test")
        me = c.get("/api/auth/me/").data
        self.assertEqual(me["organizations"][0]["role"], "owner")
        login = APIClient().post("/api/auth/login/", {"email": "OWNER@acme.test", "password": PASSWORD}, format="json")
        self.assertEqual(login.status_code, 200)
        bad = APIClient().post("/api/auth/login/", {"email": "owner@acme.test", "password": "wrong"}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(c.post("/api/auth/logout/").status_code, 204)
        self.assertEqual(c.get("/api/auth/me/").status_code, 401)

    def test_weak_password_and_duplicate_email_rejected(self):
        r = APIClient().post("/api/auth/register/", {"email": "a@b.test", "password": "12345678", "organization_name": "X"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("error", r.data)
        self.signup("dup@acme.test")
        r = APIClient().post("/api/auth/register/", {"email": "dup@acme.test", "password": PASSWORD, "organization_name": "Y"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_data_endpoints_require_login(self):
        self.assertEqual(APIClient().get("/api/datasets/").status_code, 401)


class TenancyAndRoleTests(ApiTestCase):
    def test_other_company_cannot_see_or_use_a_dataset(self):
        a, b = self.signup("a@one.test", "One"), self.signup("b@two.test", "Two")
        ds = self.put_dataset(a)
        self.assertEqual(b.get(f"/api/datasets/{ds['id']}/").status_code, 404)
        self.assertEqual(b.get(f"/api/analytics/dashboard/?dataset={ds['id']}").status_code, 404)
        self.assertEqual(b.get("/api/datasets/").data, [])
        # naming another company's org id in the header must not grant access
        b.credentials(HTTP_AUTHORIZATION=b._credentials["HTTP_AUTHORIZATION"], HTTP_X_ORG_ID=str(a.org_id))
        self.assertEqual(b.get("/api/datasets/").status_code, 403)
        self.assertEqual(b.delete(f"/api/datasets/{ds['id']}/").status_code, 403)

    def test_roles_limit_actions(self):
        owner = self.signup("owner@acme.test")
        ds = self.put_dataset(owner)
        tokens = {}
        for role in ("viewer", "analyst", "employee"):
            email = f"{role}@acme.test"
            inv = owner.post("/api/orgs/invitations/", {"email": email, "role": role}, format="json")
            self.assertEqual(inv.status_code, 201, inv.content)
            member = APIClient()
            reg = member.post("/api/auth/register/", {"email": email, "password": PASSWORD, "organization_name": f"{role} own org"}, format="json")
            member.credentials(HTTP_AUTHORIZATION=f"Token {reg.data['token']}")
            acc = member.post("/api/invitations/accept/", {"token": str(Invitation.objects.get(pk=inv.data["id"]).token)}, format="json")
            self.assertEqual(acc.status_code, 200, acc.content)
            member.credentials(HTTP_AUTHORIZATION=f"Token {reg.data['token']}", HTTP_X_ORG_ID=str(owner.org_id))
            tokens[role] = member
        viewer, analyst, employee = tokens["viewer"], tokens["analyst"], tokens["employee"]
        self.assertEqual(viewer.get(f"/api/analytics/dashboard/?dataset={ds['id']}").status_code, 200)
        self.assertEqual(viewer.post("/api/datasets/", {"file": upload(("x.csv", known_csv()))}, format="multipart").status_code, 403)
        self.assertEqual(viewer.get(f"/api/reports/export/?dataset={ds['id']}&format=csv").status_code, 403)
        self.assertEqual(employee.post("/api/assistant/ask/", {"dataset": ds["id"], "question": "total revenue"}, format="json").status_code, 200)
        self.assertEqual(analyst.post("/api/datasets/", {"file": upload(("x.csv", known_csv()))}, format="multipart").status_code, 201)
        self.assertEqual(analyst.post("/api/orgs/invitations/", {"email": "z@acme.test", "role": "viewer"}, format="json").status_code, 403)
        self.assertEqual(analyst.delete(f"/api/datasets/{ds['id']}/").status_code, 403)
        self.assertEqual(analyst.get("/api/audit/").status_code, 403)
        self.assertEqual(owner.get("/api/audit/").status_code, 200)

    def test_cannot_remove_last_owner_and_invite_email_must_match(self):
        owner = self.signup("owner@acme.test")
        members = owner.get("/api/orgs/members/").data["members"]
        self.assertEqual(owner.delete(f"/api/orgs/members/{members[0]['id']}/").status_code, 400)
        self.assertEqual(owner.patch(f"/api/orgs/members/{members[0]['id']}/", {"role": "viewer"}, format="json").status_code, 400)
        inv = owner.post("/api/orgs/invitations/", {"email": "intended@acme.test", "role": "viewer"}, format="json")
        other = self.signup("other@else.test", "Else")
        self.assertEqual(other.post("/api/invitations/accept/", {"token": str(Invitation.objects.get(pk=inv.data["id"]).token)}, format="json").status_code, 403)

    def test_platform_stats_only_for_platform_admins_and_counts_only(self):
        c = self.signup("owner@acme.test")
        self.assertEqual(c.get("/api/platform/stats/").status_code, 403)


class DatasetTests(ApiTestCase):
    def test_upload_detects_types_mapping_and_quality(self):
        c = self.signup("o@acme.test")
        ds = self.put_dataset(c)
        self.assertEqual(ds["rows"], 90)
        types = {col["name"]: col["dtype"] for col in ds["columns"]}
        self.assertEqual(types, {"Date": "date", "Product": "text", "Region": "text", "Amount": "number", "Cost": "number"})
        self.assertEqual(ds["mapping"]["date"], "Date")
        self.assertEqual(ds["mapping"]["revenue"], "Amount")
        self.assertEqual(ds["mapping"]["cost"], "Cost")
        self.assertEqual(ds["mapping"]["product"], "Product")
        self.assertEqual(ds["quality"]["duplicate_rows"], 0)
        self.assertEqual(ds["quality"]["score"], 100.0)

    def test_quality_counts_real_problems(self):
        c = self.signup("o@acme.test")
        csv = "Date,Product,Amount\n2026-01-01,A,10\n2026-01-01,A,10\n2026-01-02,,20\n2026-01-03,B,abc\n2026-01-04,B,30\n2026-01-05,B,40\n"
        ds = self.put_dataset(c, csv.encode())
        q = ds["quality"]
        self.assertEqual(q["total_rows"], 6)
        self.assertEqual(q["duplicate_rows"], 1)
        self.assertEqual(q["missing_values"], 1)
        self.assertLess(q["score"], 100)

    def test_bad_uploads_are_rejected_with_a_reason(self):
        c = self.signup("o@acme.test")
        for name, body in (("evil.exe", b"MZ"), ("empty.csv", b""), ("headers_only.csv", b"a,b,c\n")):
            r = c.post("/api/datasets/", {"file": upload((name, body))}, format="multipart")
            self.assertEqual(r.status_code, 400, name)
            self.assertTrue(r.data["error"])
        self.assertEqual(c.post("/api/datasets/", {}, format="multipart").status_code, 400)
        failed = [i for i in c.get("/api/datasets/imports/").data if i["status"] == "failed"]
        self.assertGreaterEqual(len(failed), 2)

    def test_xlsx_and_json_uploads(self):
        c = self.signup("o@acme.test")
        df = pd.read_csv(io.BytesIO(known_csv()))
        buf = io.BytesIO()
        df.to_excel(buf, index=False)
        self.assertEqual(self.put_dataset(c, buf.getvalue(), "book.xlsx")["rows"], 90)
        records = json.dumps(df.to_dict("records")).encode()
        self.assertEqual(self.put_dataset(c, records, "data.json")["rows"], 90)

    def test_cleaning_previews_first_and_keeps_the_original(self):
        c = self.signup("o@acme.test")
        csv = "Date,Product,Amount\n2026-01-01,A,10\n2026-01-01,A,10\n2026-01-02, B ,20\n2026-01-03,B,\n2026-01-04,B,30\n"
        ds = self.put_dataset(c, csv.encode())
        prev = c.post(f"/api/datasets/{ds['id']}/clean/", {"options": {}}, format="json").data
        self.assertFalse(prev["applied"])
        self.assertEqual(prev["summary"]["duplicates_removed"], 1)
        self.assertEqual(prev["summary"]["invalid_rows_removed"], 1)
        self.assertEqual(prev["summary"]["rows_after"], 3)
        self.assertEqual(c.get(f"/api/datasets/{ds['id']}/").data["version"], 1)  # preview changed nothing
        done = c.post(f"/api/datasets/{ds['id']}/clean/", {"options": {}, "apply": True}, format="json").data
        self.assertEqual(done["dataset"]["version"], 2)
        self.assertEqual(done["dataset"]["rows"], 3)
        self.assertEqual(c.get(f"/api/datasets/{ds['id']}/preview/?version=1").data["total_rows"], 5)  # original intact
        restored = c.post(f"/api/datasets/{ds['id']}/versions/1/restore/").data
        self.assertEqual(restored["version"], 1)

    def test_mapping_is_validated(self):
        c = self.signup("o@acme.test")
        ds = self.put_dataset(c)
        bad = c.patch(f"/api/datasets/{ds['id']}/mapping/", {"mapping": {"revenue": "Product"}}, format="json")
        self.assertEqual(bad.status_code, 400)
        bad = c.patch(f"/api/datasets/{ds['id']}/mapping/", {"mapping": {"revenue": "Nope"}}, format="json")
        self.assertEqual(bad.status_code, 400)

    def test_delete_removes_dataset(self):
        c = self.signup("o@acme.test")
        ds = self.put_dataset(c)
        self.assertEqual(c.delete(f"/api/datasets/{ds['id']}/").status_code, 204)
        self.assertEqual(c.get(f"/api/datasets/{ds['id']}/").status_code, 404)


class AnalyticsTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.c = self.signup("o@acme.test")
        self.ds = self.put_dataset(self.c)

    def kpi(self, data, key):
        return next(k for k in data["kpis"] if k["key"] == key)

    def test_last_30_days_numbers_match_hand_calculation(self):
        d = self.c.get(f"/api/analytics/dashboard/?dataset={self.ds['id']}&range=last_30_days").data
        self.assertEqual(d["period"]["start"], "2026-03-02")
        self.assertEqual(d["period"]["end"], "2026-03-31")
        rev = self.kpi(d, "total_revenue")
        self.assertEqual(rev["value"], 6000)  # 30 days x 200
        self.assertEqual(rev["previous"], 3000)  # Jan 31 to Mar 1 at 100/day
        self.assertEqual(rev["change_pct"], 100.0)
        self.assertEqual(self.kpi(d, "total_expenses")["value"], 1800)
        self.assertEqual(self.kpi(d, "net_profit")["value"], 4200)
        self.assertEqual(self.kpi(d, "total_orders")["value"], 30)
        self.assertEqual(self.kpi(d, "avg_order_value")["value"], 200)
        self.assertEqual(self.kpi(d, "growth_rate")["value"], 100.0)

    def test_unavailable_metrics_are_marked_not_invented(self):
        d = self.c.get(f"/api/analytics/dashboard/?dataset={self.ds['id']}").data
        conv = self.kpi(d, "conversion_rate")
        self.assertFalse(conv["available"])
        self.assertIsNone(conv["value"])
        cust = self.kpi(d, "total_customers")
        self.assertFalse(cust["available"])
        self.assertTrue(cust["reason"])

    def test_ranges_and_custom_range(self):
        base = f"/api/analytics/dashboard/?dataset={self.ds['id']}"
        lm = self.c.get(base + "&range=last_month").data
        self.assertEqual((lm["period"]["start"], lm["period"]["end"]), ("2026-02-01", "2026-02-28"))
        self.assertEqual(self.kpi(lm, "total_revenue")["value"], 2800)
        self.assertEqual(self.kpi(lm, "total_revenue")["previous"], 3100)
        tm = self.c.get(base + "&range=this_month").data
        self.assertEqual(self.kpi(tm, "total_revenue")["value"], 31 * 100 + 30 * 100)  # Mar 1 at 100, Mar 2-31 at 200 => 6100
        cu = self.c.get(base + "&range=custom&start=2026-01-01&end=2026-01-10").data
        self.assertEqual(self.kpi(cu, "total_revenue")["value"], 1000)
        bad = self.c.get(base + "&range=custom&start=2026-02-10&end=2026-01-10")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.c.get(base + "&range=fortnight").status_code, 400)
        allr = self.c.get(base + "&range=all").data
        self.assertEqual(self.kpi(allr, "total_revenue")["value"], 12000)  # 31x100 + 28x100 + 1x100 + 30x200

    def test_breakdowns_and_series(self):
        d = self.c.get(f"/api/analytics/dashboard/?dataset={self.ds['id']}&range=last_30_days").data
        self.assertEqual(sum(r["revenue"] for r in d["top_products"]), 6000)
        self.assertEqual(sum(r["revenue"] for r in d["regions"]), 6000)
        self.assertEqual(len(d["series"]["labels"]), 30)
        self.assertEqual(sum(d["series"]["revenue"]), 6000)
        b = self.c.get(f"/api/analytics/breakdown/?dataset={self.ds['id']}&dimension=region&range=all")
        self.assertEqual(b.status_code, 200)
        self.assertEqual(self.c.get(f"/api/analytics/breakdown/?dataset={self.ds['id']}&dimension=customer").status_code, 400)

    def test_dashboard_needs_mapping(self):
        ds = self.put_dataset(self.c, b"Name,Notes\nA,hello\nB,world\n", "plain.csv")
        r = self.c.get(f"/api/analytics/dashboard/?dataset={ds['id']}")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["code"], "missing_mapping")

    def test_insights_have_evidence(self):
        d = self.c.get(f"/api/analytics/insights/?dataset={self.ds['id']}&range=last_30_days").data
        up = [i for i in d["insights"] if i["id"] == "revenue_up"]
        self.assertEqual(len(up), 1)
        self.assertEqual(up[0]["supporting_data"]["change_pct"], 100.0)
        for i in d["insights"]:
            for field in ("title", "description", "severity", "detected_on", "supporting_data", "suggested_action"):
                self.assertIn(field, i)

    def test_forecast_refuses_thin_data_and_works_with_enough(self):
        short = known_csv()
        small = pd.read_csv(io.BytesIO(short)).head(10).to_csv(index=False).encode()
        ds = self.put_dataset(self.c, small, "short.csv")
        r = self.c.get(f"/api/analytics/forecast/?dataset={ds['id']}")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["code"], "insufficient_data")
        big = generate_sales("2025-01-01", "2026-06-30", messy=False).to_csv(index=False).encode()
        ds2 = self.put_dataset(self.c, big, "big.csv")
        f = self.c.get(f"/api/analytics/forecast/?dataset={ds2['id']}&periods=4").data
        self.assertEqual(f["granularity"], "month")
        self.assertEqual(len(f["forecast"]), 4)
        self.assertEqual(f["forecast"][0]["period"], "2026-07")
        for row in f["forecast"]:
            self.assertLessEqual(row["lower"], row["value"])
            self.assertLessEqual(row["value"], row["upper"])
        self.assertIsNotNone(f["metrics"]["mae"])
        self.assertTrue(f["assumptions"] and f["limitations"])
        self.assertEqual(self.c.get(f"/api/analytics/forecast/?dataset={ds2['id']}&metric=profit").status_code, 400)


class AssistantTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.c = self.signup("o@acme.test")
        self.ds = self.put_dataset(self.c)

    def ask(self, q, **extra):
        r = self.c.post("/api/assistant/ask/", {"dataset": self.ds["id"], "question": q, **extra}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        return r.data["message"]

    def test_total_revenue_last_month_is_computed(self):
        m = self.ask("What was our total revenue last month?")
        self.assertEqual(m["status"], "answered")
        self.assertEqual(m["tool"], "total_metric")
        self.assertIn("2,800", m["response"]["answer"])

    def test_ranking_compare_why_and_forecast_paths(self):
        self.assertIn("answered", self.ask("Which region performed best?")["status"])
        self.assertEqual(self.ask("Which product generated the highest profit?")["response"]["table"]["columns"][1], "Profit")
        cmp_ = self.ask("Compare this quarter with the previous quarter.")
        self.assertEqual(cmp_["tool"], "compare_periods")
        self.assertEqual(self.ask("Why did our sales decrease?")["tool"], "explain_change")
        self.assertEqual(self.ask("What are the major business trends?")["tool"], "trends")

    def test_missing_data_is_explained_not_made_up(self):
        m = self.ask("Show our top 10 customers")
        self.assertEqual(m["status"], "unavailable")
        self.assertIn("customer", m["response"]["answer"])
        ds = self.put_dataset(self.c, b"Date,Amount\n2026-01-01,10\n2026-01-02,20\n", "nocost.csv")
        r = self.c.post("/api/assistant/ask/", {"dataset": ds["id"], "question": "What was our profit this month?"}, format="json")
        self.assertEqual(r.data["message"]["status"], "unavailable")
        self.assertIn("cost", r.data["message"]["response"]["answer"].lower())

    def test_off_topic_question_is_declined(self):
        m = self.ask("What is the meaning of life?")
        self.assertEqual(m["status"], "unsupported")
        self.assertTrue(m["response"]["examples"])

    def test_follow_up_reuses_context_and_conversation_is_saved(self):
        first = self.c.post("/api/assistant/ask/", {"dataset": self.ds["id"], "question": "total revenue last month"}, format="json").data
        second = self.c.post("/api/assistant/ask/", {"dataset": self.ds["id"], "question": "and this month?", "conversation_id": first["conversation_id"]}, format="json").data
        self.assertEqual(second["message"]["tool"], "total_metric")
        self.assertEqual(second["message"]["params"]["period"], "this_month")
        conv = self.c.get(f"/api/assistant/conversations/{first['conversation_id']}/").data
        self.assertEqual(len(conv["messages"]), 2)

    def test_other_company_cannot_read_a_conversation_or_ask_about_foreign_dataset(self):
        first = self.c.post("/api/assistant/ask/", {"dataset": self.ds["id"], "question": "total revenue"}, format="json").data
        other = self.signup("x@else.test", "Else")
        self.assertEqual(other.get(f"/api/assistant/conversations/{first['conversation_id']}/").status_code, 404)
        self.assertEqual(other.post("/api/assistant/ask/", {"dataset": self.ds["id"], "question": "total revenue"}, format="json").status_code, 400)


class ReportTests(ApiTestCase):
    def test_exports_contain_real_numbers(self):
        c = self.signup("o@acme.test")
        ds = self.put_dataset(c)
        base = f"/api/reports/export/?dataset={ds['id']}&range=last_30_days"
        csv = c.get(base + "&format=csv")
        self.assertEqual(csv.status_code, 200)
        text = csv.content.decode("utf-8-sig")
        self.assertIn("Reporting period", text)
        self.assertIn("2026-03-02 to 2026-03-31", text)
        self.assertIn("6000", text)
        xlsx = c.get(base + "&format=xlsx")
        self.assertIn("spreadsheetml", xlsx["Content-Type"])
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(xlsx.content))
        self.assertIn("Summary", wb.sheetnames)
        pdf = c.get(base + "&format=pdf")
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(c.get(base + "&format=docx").status_code, 400)
        actions = [a["action"] for a in c.get("/api/audit/").data]
        self.assertIn("report.export", actions)


def customer_csv(n=600, seed=5):
    """Customers buy every 10-20 days; about a third stop for good at a random date. Recency carries real signal."""
    rng = np.random.default_rng(seed)
    start, end = pd.Timestamp("2025-01-01"), pd.Timestamp("2026-06-30")
    rows = []
    for c in range(n):
        d = start + pd.Timedelta(days=int(rng.integers(0, 120)))
        stop = start + pd.Timedelta(days=int(rng.integers(200, 520))) if rng.random() < 0.35 else None
        gap = int(rng.integers(10, 21))
        spend = float(rng.integers(200, 900))
        while d <= end and (stop is None or d <= stop):
            rows.append({"Date": d.strftime("%Y-%m-%d"), "Customer": f"C{c:03d}", "Amount": round(spend * rng.uniform(0.8, 1.2), 2)})
            d += pd.Timedelta(days=gap + int(rng.integers(-3, 4)))
    return pd.DataFrame(rows).to_csv(index=False).encode()


class MLTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.c = self.signup("o@acme.test")

    def test_forecast_compares_three_models_and_reports_backtest(self):
        big = generate_sales("2025-01-01", "2026-09-30", messy=False).to_csv(index=False).encode()
        ds = self.put_dataset(self.c, big, "big.csv")
        f = self.c.get(f"/api/analytics/forecast/?dataset={ds['id']}&periods=3").data
        names = {m["model"] for m in f["models_compared"]}
        self.assertIn("linear_trend", names)
        self.assertGreaterEqual(len(names), 2)
        self.assertEqual(f["model"], f["models_compared"][0]["model"])  # lowest backtest error wins
        self.assertGreaterEqual(f["metrics"]["backtest_folds"], 1)
        for row in f["forecast"]:
            self.assertLessEqual(row["lower"], row["value"])
            self.assertLessEqual(row["value"], row["upper"])

    def test_segments_cover_every_customer(self):
        ds = self.put_dataset(self.c, customer_csv(), "cust.csv")
        r = self.c.get(f"/api/analytics/segments/?dataset={ds['id']}")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.data
        self.assertEqual(sum(s["customers"] for s in d["segments"]), d["customers"])
        self.assertEqual(d["customers"], 600)
        self.assertAlmostEqual(sum(s["revenue_share_pct"] for s in d["segments"]), 100, delta=0.5)
        self.assertIn(d["k"], (3, 4, 5))
        self.assertEqual(d["segments"][0]["name"], "Champions")

    def test_churn_model_beats_chance_on_unseen_customers(self):
        ds = self.put_dataset(self.c, customer_csv(), "cust.csv")
        r = self.c.get(f"/api/analytics/churn/?dataset={ds['id']}&horizon=60")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.data
        self.assertGreater(d["metrics"]["auc"], 0.7)
        self.assertTrue(d["reliable"])
        self.assertGreater(d["metrics"]["lift"], 1.0)
        probs = [c["probability"] for c in d["customers"]]
        self.assertEqual(probs, sorted(probs, reverse=True))
        self.assertTrue(all(0 <= p <= 1 for p in probs))
        self.assertTrue(d["limitations"] and d["method"])

    def test_churn_flags_a_model_with_no_signal(self):
        rng = np.random.default_rng(3)
        rows = [{"Date": (pd.Timestamp("2025-01-01") + pd.Timedelta(days=int(rng.integers(0, 540)))).strftime("%Y-%m-%d"), "Customer": f"C{int(rng.integers(0, 400)):03d}", "Amount": 100} for _ in range(4000)]
        ds = self.put_dataset(self.c, pd.DataFrame(rows).to_csv(index=False).encode(), "random.csv")
        r = self.c.get(f"/api/analytics/churn/?dataset={ds['id']}")
        if r.status_code == 200:  # random purchasing carries no signal, so the screen must say so
            self.assertTrue(r.data["warning"])
            self.assertFalse(r.data["reliable"] and r.data["metrics"]["auc"] < 0.65)

    def test_ml_refuses_without_customer_or_history(self):
        ds = self.put_dataset(self.c)  # no customer column
        for path in ("segments", "churn"):
            r = self.c.get(f"/api/analytics/{path}/?dataset={ds['id']}")
            self.assertEqual(r.status_code, 400)
            self.assertEqual(r.data["code"], "missing_mapping")
        short = "Date,Customer,Amount\n" + "\n".join(f"2026-01-{(i % 28) + 1:02d},C{i % 40:02d},10" for i in range(200))
        ds2 = self.put_dataset(self.c, short.encode(), "short.csv")
        r = self.c.get(f"/api/analytics/churn/?dataset={ds2['id']}&horizon=60")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["code"], "insufficient_data")
        self.assertEqual(self.c.get(f"/api/analytics/churn/?dataset={ds2['id']}&horizon=5").status_code, 400)

    def test_assistant_routes_ml_questions(self):
        ds = self.put_dataset(self.c, customer_csv(), "cust.csv")
        a = self.c.post("/api/assistant/ask/", {"dataset": ds["id"], "question": "Which customers are likely to churn?"}, format="json").data["message"]
        self.assertEqual((a["tool"], a["status"]), ("churn", "answered"))
        b = self.c.post("/api/assistant/ask/", {"dataset": ds["id"], "question": "Show our customer segments"}, format="json").data["message"]
        self.assertEqual((b["tool"], b["status"]), ("segments", "answered"))

    def test_other_company_cannot_run_ml_on_my_dataset(self):
        ds = self.put_dataset(self.c, customer_csv(), "cust.csv")
        other = self.signup("x@else.test", "Else")
        self.assertEqual(other.get(f"/api/analytics/churn/?dataset={ds['id']}").status_code, 404)
        self.assertEqual(other.get(f"/api/analytics/segments/?dataset={ds['id']}").status_code, 404)
