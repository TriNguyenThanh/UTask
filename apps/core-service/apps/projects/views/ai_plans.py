"""Work HTTP views for verifying and applying AI chat plans."""

from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.generics import GenericAPIView

from apps.messaging.services.receipts import receipt_scope, require_key
from apps.projects.serializers.ai_plans import (
    ApplyChatPlanInputSerializer,
    ApplyChatPlanResultSerializer,
)
from apps.projects.services.ai_plans import apply_chat_plan, get_chat_plan_receipt
from config.api_documentation import ERRORS, envelope_schema

APPLY_ENVELOPE = envelope_schema("ApplyChatPlanEnvelope", ApplyChatPlanResultSerializer)
RECEIPT_ENVELOPE = envelope_schema("ChatPlanReceiptEnvelope", ApplyChatPlanResultSerializer)
IDEMPOTENCY_HEADER = OpenApiParameter(
    "Idempotency-Key", str, OpenApiParameter.HEADER, required=True
)


class ProjectChatPlanApplyView(GenericAPIView):
    serializer_class = ApplyChatPlanInputSerializer

    @extend_schema(
        operation_id="work_project_chat_plan_apply",
        request=ApplyChatPlanInputSerializer,
        parameters=[IDEMPOTENCY_HEADER],
        responses={
            200: APPLY_ENVELOPE,
            **ERRORS,
            422: OpenApiResponse(
                response=ERRORS[422],
                description=(
                    "BUDGET_EXCEEDED: kế hoạch vượt giới hạn kiểm tra; cần chia nhỏ. "
                    "VALIDATION_ERROR: thông tin xác minh kế hoạch không hợp lệ."
                ),
            ),
        },
    )
    def post(self, request, project_id):
        key = require_key(request)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return apply_chat_plan(
            request.user,
            project_id,
            serializer.validated_data,
            receipt_scope(request, key),
            bearer=request.META.get("HTTP_AUTHORIZATION"),
            trace_id=getattr(request, "trace_id", None) or request.META.get("HTTP_X_TRACE_ID"),
        )


class ProjectChatPlanReceiptView(GenericAPIView):
    serializer_class = ApplyChatPlanResultSerializer

    @extend_schema(
        operation_id="work_project_chat_plan_receipt",
        responses={200: RECEIPT_ENVELOPE, **ERRORS},
    )
    def get(self, request, project_id, plan_id):
        return get_chat_plan_receipt(request.user, project_id, plan_id)
