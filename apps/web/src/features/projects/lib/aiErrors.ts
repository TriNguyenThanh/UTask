import { ApiError } from "@/lib/api/errors";

const UNAVAILABLE = "AI tạm thời không khả dụng. Vui lòng thử lại sau.";

/**
 * Thông báo cho lỗi gọi AI. Chuỗi rỗng = không hiện gì (người dùng tự hủy).
 * Không chuyển nguyên `error.message`: lỗi do gateway (HTML 502/503/504) hay AI Service (tiếng Anh/nội bộ)
 * không dành cho người dùng cuối; chỉ phân nhánh theo `error.code` và HTTP status.
 */
export function aiErrorMessage(error: unknown): string {
  if (error instanceof DOMException && error.name === "AbortError") return "";
  if (!(error instanceof ApiError)) return "Không gọi được AI.";
  switch (error.code) {
    case "RATE_LIMITED":
      // 429 có thời gian chờ = giới hạn tần suất/số yêu cầu đang chạy. 429 không có (BUDGET_EXCEEDED) = một yêu cầu
      // vượt giới hạn xử lý của AI; chờ không giúp ích nên khuyên thử lại hoặc rút gọn nội dung.
      return error.retryAfterSeconds === null
        ? "AI đã đạt giới hạn xử lý cho yêu cầu này. Hãy thử lại hoặc rút gọn nội dung."
        : `Bạn gửi yêu cầu AI quá nhanh hoặc còn yêu cầu chưa xong. Thử lại sau ${error.retryAfterSeconds} giây.`;
    case "AUTHENTICATION_REQUIRED":
      return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
    case "TARGET_ACCESS_DENIED":
      return "Bạn không có quyền dùng AI cho mục này.";
    case "INVALID_INPUT":
    case "INVALID_REQUEST":
      return "Dữ liệu gửi cho AI không hợp lệ. Hãy kiểm tra lại nội dung đã nhập.";
    case "REQUEST_NOT_FOUND":
      return "Không còn yêu cầu AI này. Hãy tạo yêu cầu mới.";
    case "OUTPUT_VALIDATION_FAILED":
      return "AI chưa tạo được kết quả hợp lệ. Hãy thử lại.";
    case "PROVIDER_UNAVAILABLE":
      return UNAVAILABLE;
    case "WORKFLOW_TIMEOUT":
      return "AI xử lý quá lâu. Vui lòng thử lại.";
    default:
      if (error.status === 0) return "Không thể kết nối đến máy chủ. Hãy kiểm tra mạng rồi thử lại.";
      // Gateway trả trang HTML 502/503/504 khi AI Service chưa chạy: không có `error.code`.
      if (error.code === null && (error.status === 502 || error.status === 503 || error.status === 504)) {
        return UNAVAILABLE;
      }
      return "Không gọi được AI. Vui lòng thử lại.";
  }
}
