import { VERSION_CONFLICT } from "@/features/courses/lib/groupErrors";
import { ApiError } from "@/lib/api/errors";

export const STALE_CLASS_MESSAGE = "Lớp học đã thay đổi, hãy xem lại dữ liệu mới rồi thử lại.";
export const CLASS_NOT_OPEN_MESSAGE = "Lớp đã đóng, thao tác này không được phép.";

/** Lỗi lệnh lớp: xung đột phiên bản dùng câu chung, lớp không còn mở dùng câu riêng, lỗi khác giữ lời của server. */
export function classErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return "Không thể thực hiện thao tác. Vui lòng thử lại.";
  }
  if (error.code === VERSION_CONFLICT) return STALE_CLASS_MESSAGE;
  if (error.code === "CLASS_NOT_OPEN") return CLASS_NOT_OPEN_MESSAGE;
  return error.message;
}
