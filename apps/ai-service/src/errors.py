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

    def __str__(self) -> str:
        return self.message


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
