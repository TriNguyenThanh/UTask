"""Lỗi có thể công bố; không chứa raw output, credential hoặc lỗi SDK."""

from dataclasses import dataclass, field

CONTEXT_REJECTION_NOTE = "context_http_422"


@dataclass
class ServiceError(Exception):
    code: str
    message: str
    status_code: int
    retryable: bool = False
    details: dict[str, object] = field(default_factory=dict)
    request_id: str | None = None
    report_deadletter: bool = field(default=False, repr=False, compare=False)
    deadletter_attempts: int = field(default=0, repr=False, compare=False)

    def __str__(self) -> str:
        return self.message


DEFAULT_PLAN_INVALID_MESSAGE = (
    "Kế hoạch chưa đầy đủ hoặc có dữ liệu không hợp lệ. Vui lòng xem lại."
)
PLAN_INVALID_REASON_MESSAGES: dict[str, str] = {
    "active_sprint_missing_scope_change_reason": (
        "Cần cung cấp lý do điều chỉnh phạm vi khi đưa công việc vào chu kỳ đang chạy."
    ),
    "clear_active_sprint_missing_scope_change_reason": (
        "Cần cung cấp lý do điều chỉnh phạm vi khi rút công việc khỏi chu kỳ đang chạy."
    ),
    "scope_change_reason_without_sprint": (
        "Chỉ nhập lý do điều chỉnh phạm vi khi có thay đổi chu kỳ của công việc."
    ),
    "sprint_status_not_editable": "Không thể đưa công việc vào chu kỳ đã hoàn thành.",
    "clear_completed_sprint_not_allowed": "Không thể rút công việc khỏi chu kỳ đã hoàn thành.",
    "direct_sprint_transfer_not_allowed": (
        "Cần rút công việc khỏi chu kỳ hiện tại trước khi đưa sang chu kỳ khác."
    ),
    "sprint_switch_missing_clear_dependency": (
        "Cần rút công việc khỏi chu kỳ hiện tại trước khi đưa sang chu kỳ mới."
    ),
    "completed_sprint_immutable": (
        "Không thể chỉnh sửa hoặc thay đổi trạng thái của chu kỳ đã hoàn thành."
    ),
    "start_sprint_requires_draft_and_dates": (
        "Chu kỳ cần ở trạng thái dự kiến và có đủ ngày bắt đầu, ngày kết thúc trước khi bắt đầu."
    ),
    "start_sprint_conflicts_with_active_sprint": (
        "Dự án đang có một chu kỳ khác đang chạy nên chưa thể bắt đầu chu kỳ này."
    ),
    "complete_sprint_requires_active_status": "Chỉ có thể hoàn thành chu kỳ đang chạy.",
    "complete_sprint_target_invalid": (
        "Chu kỳ nhận công việc dang dở phải là một chu kỳ dự kiến khác."
    ),
    "active_sprint_requires_dates": ("Chu kỳ đang chạy phải giữ đủ ngày bắt đầu và ngày kết thúc."),
    "sprint_date_range_invalid": "Ngày kết thúc của chu kỳ phải từ ngày bắt đầu trở đi.",
}


def plan_invalid_message(reason: str | None = None) -> str:
    """Thông báo tiếng Việt an toàn, dễ hiểu cho từng nguyên nhân kế hoạch chưa hợp lệ."""
    return PLAN_INVALID_REASON_MESSAGES.get(reason or "", DEFAULT_PLAN_INVALID_MESSAGE)


def failure(code: str, status: int = 503, *, retryable: bool = False) -> ServiceError:
    messages = {
        "AUTHENTICATION_REQUIRED": "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.",
        "AUTH_UNAVAILABLE": "Chưa xác minh được phiên đăng nhập. Vui lòng thử lại sau.",
        "SERVICE_AUTHENTICATION_FAILED": (
            "Chưa thể xác minh yêu cầu xử lý. Vui lòng liên hệ người quản trị nếu lỗi tiếp diễn."
        ),
        "TARGET_ACCESS_DENIED": "Không có quyền trên tài nguyên yêu cầu.",
        "CONTEXT_UNAVAILABLE": "Chưa lấy được dữ liệu cần thiết để phân tích.",
        "CONTEXT_INVALID": "Chưa xác minh được dữ liệu cần thiết để phân tích.",
        "CONTEXT_TOO_LARGE": (
            "Dữ liệu đọc quá lớn cho một lượt. Vui lòng thu gọn phạm vi hoặc giảm số mục mỗi trang."
        ),
        "CONTEXT_STALE": "Dữ liệu đã quá cũ để phân tích. Vui lòng gửi lại yêu cầu.",
        "PROVIDER_UNAVAILABLE": "Nhà cung cấp mô hình không sẵn sàng.",
        "OUTPUT_VALIDATION_FAILED": "Chưa tạo được đề xuất hợp lệ. Vui lòng diễn đạt lại yêu cầu.",
        "BUDGET_EXCEEDED": (
            "Yêu cầu này vượt giới hạn xử lý của một lượt. "
            "Vui lòng thu gọn phạm vi hoặc chia thành các yêu cầu nhỏ hơn."
        ),
        "WORKFLOW_TIMEOUT": "Yêu cầu vượt thời gian xử lý cho phép. Vui lòng gửi lại yêu cầu.",
        "IDEMPOTENCY_CONFLICT": "Mã gửi yêu cầu đã được dùng cho nội dung khác.",
        "INTERNAL_ERROR": "Chưa xử lý được yêu cầu. Vui lòng thử lại sau.",
    }
    return ServiceError(code, messages[code], status, retryable)


def public_error(error: ServiceError) -> ServiceError:
    """Chuẩn hóa HTTP status, giữ mã nguyên nhân và reason tương thích caller cũ."""
    statuses = {
        "AUTH_UNAVAILABLE": 503,
        "CONTEXT_UNAVAILABLE": 503,
        "CONTEXT_INVALID": 502,
        "CONTEXT_STALE": 409,
        "BUDGET_EXCEEDED": 422,
    }
    if error.code not in statuses:
        return error
    return ServiceError(
        error.code,
        error.message,
        statuses[error.code],
        False if error.code == "BUDGET_EXCEEDED" else error.retryable,
        {**error.details, "reason": error.code},
        error.request_id,
    )


def public_error_payload(error: ServiceError, request_id: str | None = None) -> dict[str, object]:
    """Cùng thông tin chẩn đoán an toàn cho HTTP, trạng thái lượt và SSE."""
    error = public_error(error)
    return {
        "code": error.code,
        "message": error.message,
        "details": error.details,
        "request_id": error.request_id or request_id,
        "retryable": error.retryable,
    }
