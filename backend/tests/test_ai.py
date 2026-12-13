import json

from django.test import override_settings

from assistant import llm
from tests.test_api import ApiTestCase


class AnalystTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.c = self.signup("ai@acme.test")
        self.ds = self.put_dataset(self.c)

    def ask(self, q):
        r = self.c.post("/api/assistant/ask/", {"dataset": self.ds["id"], "question": q}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        return r.data["message"]["response"]

    def test_structured_fields(self):
        r = self.ask("What was our total revenue last month?")
        for k in ("direct_answer", "supporting_figures", "data_used", "explanation", "recommendations", "limitations", "confidence", "period"):
            self.assertIn(k, r)
        self.assertIn("No language model was used", r["source"])

    def test_biggest_problems_and_improve(self):
        r = self.ask("What are the biggest problems in this business?")
        self.assertEqual(r["status"], "answered")
        self.assertTrue(all(i["finding_type"] == "statistical" and i["why_it_matters"] for i in r["insights"]))
        r2 = self.ask("What should I improve to increase revenue?")
        self.assertEqual(r2["status"], "answered")

    def test_insights_carry_confidence_and_explanations(self):
        d = self.c.get(f"/api/analytics/insights/?dataset={self.ds['id']}&range=last_30_days").data
        items = d["insights"] if isinstance(d, dict) else d
        for i in items:
            self.assertIn(i["confidence"], ("high", "medium", "low"))
            self.assertIn("possible_explanations", i)

    def test_unsupported_without_llm_does_not_guess(self):
        self.assertEqual(self.ask("Write me a poem")["status"], "unsupported")


class LlmGuardTests(ApiTestCase):
    @override_settings(LLM_PROVIDER="anthropic", LLM_API_KEY="k", LLM_MODEL="m")
    def test_plan_only_allows_approved_tools_and_params(self):
        send = lambda p: {"content": [{"type": "text", "text": json.dumps({"tool": "total_metric", "params": {"metric": "profit", "period": "last_month", "sql": "DROP"}})}]}
        tool, params = llm.plan("how much did we earn", send)
        self.assertEqual(tool, "total_metric")
        self.assertNotIn("sql", params)
        bad = lambda p: {"content": [{"type": "text", "text": json.dumps({"tool": "run_sql", "params": {}})}]}
        self.assertEqual(llm.plan("x", bad), (None, {}))
        broken = lambda p: (_ for _ in ()).throw(RuntimeError("down"))
        self.assertEqual(llm.plan("x", broken), (None, {}))

    @override_settings(LLM_PROVIDER="anthropic", LLM_API_KEY="k", LLM_MODEL="m")
    def test_narration_rejected_when_it_invents_numbers(self):
        resp = {"answer": "Revenue was 1,200.", "supporting_figures": {"rows": [["Revenue", 1200]]}}
        good = lambda p: {"content": [{"type": "text", "text": "Revenue came to 1,200 in total."}]}
        bad = lambda p: {"content": [{"type": "text", "text": "Revenue was 1,200, up 35%."}]}
        self.assertIsNotNone(llm.narrate("q", resp, good))
        self.assertIsNone(llm.narrate("q", resp, bad))

    def test_disabled_without_key(self):
        self.assertFalse(llm.enabled())
        self.assertIsNone(llm.narrate("q", {"answer": "a"}))


class ReportAndDrilldownTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.c = self.signup("rp@acme.test")
        self.ds = self.put_dataset(self.c)

    def test_every_report_type_and_format(self):
        for t in ("executive", "sales", "financial", "customer", "forecast", "quality"):
            for f in ("csv", "xlsx", "pdf"):
                r = self.c.get(f"/api/reports/export/?dataset={self.ds['id']}&format={f}&type={t}&range=last_30_days")
                self.assertEqual(r.status_code, 200, (t, f, r.content[:200]))
        r = self.c.get(f"/api/reports/export/?dataset={self.ds['id']}&format=csv&type=bogus")
        self.assertEqual(r.status_code, 400)
        csv = self.c.get(f"/api/reports/export/?dataset={self.ds['id']}&format=csv&type=forecast").content.decode("utf-8-sig")
        self.assertIn("Limitations", csv)

    def test_suggestions_and_drilldown(self):
        d = self.c.get(f"/api/datasets/{self.ds['id']}/").data
        self.assertTrue(any(s["available"] for s in d["suggestions"]))
        r = self.c.get(f"/api/analytics/drilldown/?dataset={self.ds['id']}&dimension=product&value=A&range=last_30_days")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["value"], "A")
        self.assertEqual(self.c.get(f"/api/analytics/drilldown/?dataset={self.ds['id']}&dimension=product&value=ZZ").status_code, 400)
