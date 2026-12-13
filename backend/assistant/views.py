from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.audit import audit
from accounts.permissions import require
from analytics import engine
from django.core.exceptions import ValidationError as DjangoValidationError

from accounts.guest import consume
from datasets.models import Dataset
from datasets.services import DatasetError

from . import llm, tools
from .models import AIConversation, AIQueryLog


def _log_json(log):
    return {"id": log.id, "question": log.question, "tool": log.tool, "params": log.params, "status": log.status, "response": log.response, "created_at": log.created_at}


class AskView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ask"

    def post(self, request):
        m = require(request, "assistant")
        question = (request.data.get("question") or "").strip()
        if not question:
            raise ValidationError({"question": "Type a question."})
        if len(question) > 500:
            raise ValidationError({"question": "Please keep questions under 500 characters."})
        try:
            dataset = Dataset.objects.select_related("current_version").get(public_id=request.data.get("dataset"), organization=m.organization)
        except (Dataset.DoesNotExist, ValueError, TypeError, DjangoValidationError):
            raise ValidationError({"dataset": "Choose one of your datasets."})

        consume(request, "ai_questions", settings.GUEST_MAX_AI_QUESTIONS, "AI questions")
        conv = None
        if request.data.get("conversation_id"):
            conv = get_object_or_404(AIConversation, pk=request.data["conversation_id"], organization=m.organization, user=request.user)
        if conv is None:
            conv = AIConversation.objects.create(organization=m.organization, user=request.user, dataset=dataset, title=question[:80])

        previous = conv.messages.exclude(tool="").order_by("-id").first()
        tool, params = tools.classify(question, {"tool": previous.tool, "params": previous.params} if previous else None)
        used_llm = False
        if tool is None and llm.enabled():
            tool, params = llm.plan(question)
            used_llm = tool is not None
        if tool is None:
            response = {
                "status": "unsupported",
                "answer": "I can only answer questions I can calculate from your data, so I don't want to guess at this one. Try asking about totals, top products/customers/regions, comparisons between periods, trends, forecasts, or why sales changed.",
                "examples": tools.EXAMPLES,
            }
        else:
            try:
                df = engine.build_frame(dataset)
                response = tools.run_tool(tool, params, df)
                response = tools.structure(response, tool, df, dataset, params)
                if response.get("status") == "answered" and llm.enabled():
                    text = llm.narrate(question, response)
                    if text:
                        response["explanation"] = text
                        response["explanation_by_model"] = True
            except (engine.AnalyticsError, DatasetError) as exc:
                response = {"status": "unavailable", "answer": str(exc)}
        response["source"] = "Every number is calculated from your dataset by fixed analysis code." + (" A language model chose the analysis and/or worded the explanation; it did not produce any figure." if (used_llm or response.get("explanation_by_model")) else " No language model was used.")
        log = AIQueryLog.objects.create(conversation=conv, organization=m.organization, user=request.user, question=question, tool=tool or "", params=params, status=response["status"], response=response)
        audit(request, "assistant.ask", organization=m.organization, target=dataset.name, detail={"tool": tool, "status": response["status"]})
        return Response({"conversation_id": conv.id, "message": _log_json(log)})


class ConversationListView(APIView):
    def get(self, request):
        m = require(request, "assistant")
        rows = AIConversation.objects.select_related("dataset").filter(organization=m.organization, user=request.user)[:30]
        return Response([{"id": c.id, "title": c.title, "dataset": str(c.dataset.public_id) if c.dataset else None, "created_at": c.created_at} for c in rows])


class ConversationDetailView(APIView):
    def get(self, request, pk):
        m = require(request, "assistant")
        conv = get_object_or_404(AIConversation.objects.select_related("dataset"), pk=pk, organization=m.organization, user=request.user)
        return Response({"id": conv.id, "title": conv.title, "dataset": str(conv.dataset.public_id) if conv.dataset else None, "messages": [_log_json(x) for x in conv.messages.all()]})


class ExamplesView(APIView):
    def get(self, request):
        require(request, "assistant")
        return Response({"examples": tools.EXAMPLES})
