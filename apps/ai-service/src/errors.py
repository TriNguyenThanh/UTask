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
        "TARGET_ACCESS_DENIED": "Không có quyền trên tài nguyên yêu cầu.",
        "CONTEXT_UNAVAILABLE": "Chưa lấy được dữ liệu cần thiết để phân tích.",
        "CONTEXT_INVALID": "Chưa xác minh được dữ liệu cần thiết để phân tích.",
        "CONTEXT_STALE": "Dữ liệu đã quá cũ để phân tích. Vui lòng gửi lại yêu cầu.",
        "PROVIDER_UNAVAILABLE": "Nhà cung cấp mô hình không sẵn sàng.",
        "OUTPUT_VALIDATION_FAILED": "Chưa tạo được đề xuất hợp lệ. Vui lòng diễn đạt lại yêu cầu.",
        "BUDGET_EXCEEDED": "Đã hết giới hạn thực thi.",
        "WORKFLOW_TIMEOUT": "Yêu cầu vượt thời gian xử lý cho phép. Vui lòng gửi lại yêu cầu.",
        "IDEMPOTENCY_CONFLICT": "Mã gửi yêu cầu đã được dùng cho nội dung khác.",
        "INTERNAL_ERROR": "Chưa xử lý được yêu cầu. Vui lòng thử lại sau.",
    }
    return ServiceError(code, messages[code], status, retryable)


def public_error(error: ServiceError) -> ServiceError:
    """Chuẩn hóa lỗi công khai; chi tiết nội bộ được biểu diễn bằng reason."""
    mapping = {
        "AUTH_UNAVAILABLE": ("INTERNAL_ERROR", 500),
        "CONTEXT_UNAVAILABLE": ("PROVIDER_UNAVAILABLE", 502),
        "CONTEXT_INVALID": ("INTERNAL_ERROR", 500),
        "CONTEXT_STALE": ("PROVIDER_UNAVAILABLE", 502),
        "BUDGET_EXCEEDED": ("RATE_LIMITED", 429),
    }
    if error.code not in mapping:
        return error
    code, status = mapping[error.code]
    return ServiceError(
        code,
        error.message,
        status,
        error.retryable,
        {**error.details, "reason": error.code},
        error.request_id,
    )
