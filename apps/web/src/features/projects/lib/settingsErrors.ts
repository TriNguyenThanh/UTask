import { ApiError } from "@/lib/api/errors";

/** Thông báo cho lệnh ghi ở màn cài đặt dự án (trạng thái, nhãn). */
export function settingsWriteErrorMessage(error: unknown): string {
  const fallback = "Không thể lưu thay đổi. Vui lòng thử lại.";
  if (!(error instanceof ApiError)) return fallback;
  if (error.code === "VALIDATION_ERROR" || error.code === "INVALID_OPERATION") {
    return error.message || "Thay đổi không hợp lệ. Vui lòng kiểm tra lại.";
  }
  switch (error.status) {
    case 0:
      return "Mất kết nối đến máy chủ. Thay đổi chưa được lưu.";
    case 401:
      return "Phiên đăng nhập đã hết hạn.";
    case 403:
      return "Chỉ Trưởng nhóm được thay đổi cài đặt dự án, và dự án đã lưu trữ thì không sửa được.";
    case 404:
      return "Mục này không còn tồn tại. Hãy tải lại trang.";
    case 409:
      return "Dữ liệu vừa được người khác thay đổi. Danh sách đã được tải lại, hãy thử lại.";
    case 422:
      return "Thay đổi không hợp lệ. Vui lòng kiểm tra lại.";
    default:
      return fallback;
  }
}

/**
 * Lỗi khi chọn hoặc ngắt repository. Backend trả `VERSION_CONFLICT` khi thế hệ kết nối đã đổi, `OPERATION_CONFLICT`
 * khi dự án còn yêu cầu kết nối chưa xong (câu của backend đã là tiếng Việt cho người dùng) và 503 khi Integration
 * không dùng được.
 */
export function repositoryWriteErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "VERSION_CONFLICT") return "Kết nối repository vừa được thay đổi. Dữ liệu đã được tải lại, hãy thử lại.";
    if (error.code === "OPERATION_CONFLICT" && error.message) return error.message;
    if (error.status === 503) return "Chưa kết nối được tới GitHub lúc này. Vui lòng thử lại sau.";
  }
  return settingsWriteErrorMessage(error);
}
