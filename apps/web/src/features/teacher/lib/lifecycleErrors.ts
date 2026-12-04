import { ApiError } from "@/lib/api/errors";

export function lifecycleErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 409) {
    if (error.code === "VERSION_CONFLICT") return "Dữ liệu đã thay đổi. Hãy xem lại dữ liệu mới rồi thử lại.";
    if (error.code === "CLASS_NOT_OPEN") return "Lớp không còn mở. Hãy mở lại lớp trước khi thực hiện thao tác này.";
    if (error.code === "SOLE_LEADER_DISSOLVE_REQUIRED") return "Trưởng nhóm đang là thành viên duy nhất. Hãy xác nhận giải thể nhóm trước khi tiếp tục.";
    if (error.code === "GROUPING_PRECONDITIONS_UNMET") return "Vẫn còn sinh viên chưa có nhóm hoặc nhóm chưa đủ sĩ số tối thiểu.";
  }
  if (error instanceof ApiError && error.status === 403) return "Bạn không có quyền thực hiện thao tác này trong lớp.";
  if (error instanceof ApiError && (error.status === 400 || error.status === 422)) return "Thông tin chưa hợp lệ. Hãy kiểm tra lý do và dữ liệu đang hiển thị.";
  return "Không thể thực hiện thao tác. Vui lòng thử lại.";
}
