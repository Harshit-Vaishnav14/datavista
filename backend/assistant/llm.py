"""Optional language-model layer. Disabled unless LLM_PROVIDER, LLM_API_KEY and LLM_MODEL are set in the environment.

The model never sees raw rows and never produces numbers that reach the user:
  * plan():     turns a question the keyword router could not understand into one APPROVED tool + params.
  * narrate():  rewrites the explanation of an already verified result. Output is rejected if it
                contains any number that is not present in the verified result.
Any failure, timeout or rejected output silently falls back to the deterministic answer.
"""
import json
import re
import urllib.request

from django.conf import settings

from . import tools


def enabled():
    return bool(settings.LLM_PROVIDER == "anthropic" and settings.LLM_API_KEY and settings.LLM_MODEL)


def _transport(payload):
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(payload).encode(),
        headers={"content-type": "application/json", "x-api-key": settings.LLM_API_KEY, "anthropic-version": "2023-06-01"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=settings.LLM_TIMEOUT) as resp:  # noqa: S310 - fixed https URL
        return json.loads(resp.read().decode())


def _call(system, user, send=None):
    body = (send or _transport)({"model": settings.LLM_MODEL, "max_tokens": 400, "system": system, "messages": [{"role": "user", "content": user}]})
    return "".join(b.get("text", "") for b in body.get("content", []) if b.get("type") == "text").strip()


def plan(question, send=None):
    """Return (tool, params) from the approved allowlist, or (None, {})."""
    if not enabled() and send is None:
        return None, {}
    system = (
        "You route business-analytics questions to one approved tool. Reply with JSON only: "
        '{"tool": <name or null>, "params": {...}}. Allowed tools: ' + ", ".join(sorted(tools.TOOL_NAMES)) + ". "
        "params may only contain: period (one of " + ", ".join(sorted(tools.PERIOD_KEYS)) + "), metric (revenue|profit|cost|orders|aov|customers), "
        "dimension (product|customer|region|category), n (1-20), periods (1-12). Use null if no tool fits. Never answer the question."
    )
    try:
        raw = _call(system, question[:500], send)
        data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
    except Exception:  # noqa: BLE001 - any failure means "no plan"
        return None, {}
    tool = data.get("tool")
    if tool not in tools.TOOL_NAMES:
        return None, {}
    raw_params = data.get("params") if isinstance(data.get("params"), dict) else {}
    clean = {}
    if raw_params.get("period") in tools.PERIOD_KEYS and raw_params.get("period") != "custom":
        clean["period"] = raw_params["period"]
    if raw_params.get("metric") in tools.METRIC_LABEL:
        clean["metric"] = raw_params["metric"]
    if raw_params.get("dimension") in tools.DIMENSIONS:
        clean["dimension"] = raw_params["dimension"]
    for key, hi in (("n", 20), ("periods", 12)):
        v = raw_params.get(key)
        if isinstance(v, int) and 1 <= v <= hi:
            clean[key] = v
    defaults = {"total_metric": {"metric": "revenue", "period": "last_30_days"}, "rank": {"dimension": "product", "metric": "revenue", "n": 5, "ascending": False, "period": "all"}, "forecast": {"metric": "revenue", "periods": 3}}
    params = {**defaults.get(tool, {"period": "last_30_days"}), **clean}
    if tool in ("compare_periods", "explain_change", "declining_products", "trends", "business_problems", "improve_revenue"):
        params.setdefault("period", "last_30_days")
    return tool, params


NUM = re.compile(r"\d[\d,]*\.?\d*")


def _numbers(text):
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(text)}


def narrate(question, response, send=None):
    """A plain-language explanation of a verified result, or None if the model is off or strays from the facts."""
    if not enabled() and send is None:
        return None
    facts = json.dumps({"answer": response["answer"], "table": response.get("supporting_figures"), "period": response.get("period")}, default=str)[:6000]
    system = "Explain the verified analytics result below in 2-3 plain sentences for a business owner. Use ONLY numbers that appear in the data. Do not add causes as facts, advice, or new figures."
    try:
        text = _call(system, f"Question: {question[:500]}\nVerified result: {facts}", send)
    except Exception:  # noqa: BLE001
        return None
    allowed = _numbers(facts)
    if not text or any(n not in allowed for n in _numbers(text)):
        return None
    return text
