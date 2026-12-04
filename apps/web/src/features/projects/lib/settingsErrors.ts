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
