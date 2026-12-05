import { ApiError } from "@/lib/api/errors";
import { groupErrorMessage } from "@/features/courses/lib/groupErrors";

const messages: Record<string, string> = {
  GROUP_FULL: "Nhóm đã đủ thành viên. Hãy chọn nhóm khác.",
  GROUP_NOT_RECRUITING: "Nhóm đã ngừng tuyển thành viên. Hãy chọn nhóm khác.",
  GROUP_ARCHIVED: "Nhóm đã được lưu trữ, bạn không thể thay đổi nhóm.",
  ALREADY_IN_GROUP: "Yêu cầu không còn hợp lệ vì đã có nhóm trong lớp này. Hãy tải lại trang để xem nhóm hiện tại.",
  PENDING_JOIN_REQUEST_EXISTS: "Bạn đang có yêu cầu chờ duyệt. Hãy hủy yêu cầu đó trước khi gửi yêu cầu mới.",
  JOIN_REQUEST_NOT_PENDING: "Yêu cầu đã được xử lý. Danh sách sẽ được tải lại.",
  ENROLLMENT_INACTIVE: "Sinh viên không còn tham gia lớp nên không thể gia nhập nhóm.",
  TOPIC_NOT_EDITABLE: "Đề tài đang chờ duyệt hoặc đã được duyệt nên không thể chỉnh sửa.",
  TOPIC_NOT_SUBMITTABLE: "Hãy lưu đề tài thành bản nháp trước khi gửi duyệt.",
  TOPIC_NOT_PENDING: "Đề tài không còn chờ duyệt. Vui lòng xem nội dung mới nhất.",
  CLASS_NOT_OPEN: "Lớp không còn mở nên chưa thực hiện được thao tác này. Hãy liên hệ Giảng viên phụ trách.",
  PERMISSION_DENIED: "Bạn không có quyền thực hiện thao tác này. Chỉ Trưởng nhóm hoặc Giảng viên phụ trách mới làm được.",
  VALIDATION_ERROR: "Thông tin chưa hợp lệ. Hãy kiểm tra độ dài và các trường bắt buộc.",
};
export function groupFormationErrorMessage(error: unknown) {
  return error instanceof ApiError ? messages[error.code ?? ""] ?? groupErrorMessage(error) : groupErrorMessage(error);
}
export function parseSkillList(value: string) {
  return value.split(",").map((skill) => skill.trim()).filter(Boolean);
}
export function validSkillList(skills: string[]) {
  return skills.length <= 10 && skills.every((skill) => skill.length <= 50);
}
