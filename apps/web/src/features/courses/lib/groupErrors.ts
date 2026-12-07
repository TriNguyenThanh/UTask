import { ApiError } from "@/lib/api/errors";

/** Mã lỗi khi phiên bản gửi lên không còn khớp nhóm trên server. */
export const VERSION_CONFLICT = "VERSION_CONFLICT";

export const STALE_GROUP_MESSAGE = "Dữ liệu nhóm đã thay đổi, hãy thử lại.";

/** Thông báo nghiệp vụ cho lệnh nhóm; không hiển thị lỗi nội bộ của máy chủ. */
export function groupErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return "Không thể thực hiện thao tác. Vui lòng thử lại.";
  }
  switch (error.code) {
    case VERSION_CONFLICT:
      return STALE_GROUP_MESSAGE;
    case "CLASS_NOT_OPEN":
      return "Lớp đã đóng hoặc được lưu trữ. Bạn không thể thay đổi nhóm.";
    case "SOLE_LEADER_DISSOLVE_REQUIRED":
      return "Bạn là thành viên cuối cùng của nhóm. Hãy giải thể nhóm thay vì rời nhóm.";
    case "LEADER_SUCCESSOR_REQUIRED":
      return "Nhóm vừa có thêm thành viên. Hãy chuyển quyền Trưởng nhóm cho một thành viên trước khi rời nhóm.";
    case "GROUPING_LOCKED":
      return "Lớp đã chốt nhóm. Hãy liên hệ giảng viên phụ trách nếu cần thay đổi.";
    case "GROUP_FULL":
      return "Nhóm đã đủ số thành viên tối đa.";
    case "PERMISSION_DENIED":
      return "Bạn không có quyền thực hiện thao tác này.";
    case "ACCESS_CODE_EXPIRED":
      return "Mã mời nhóm không còn hiệu lực. Hãy xin mã mới.";
    default:
      return "Không thể thực hiện thao tác. Vui lòng kiểm tra lại thông tin và thử lại.";
  }
}

/** 409 nghĩa là dữ liệu đang hiển thị có thể đã cũ: cần tải lại. */
export function isConflict(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409;
}
