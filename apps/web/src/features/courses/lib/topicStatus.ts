import type { TopicStatus } from "@/features/courses/types";

export const TOPIC_STATUS: Record<TopicStatus, { label: string; className: string }> = {
  draft: { label: "CHƯA CÓ ĐỀ TÀI", className: "border-dashed bg-secondary text-muted-foreground" },
  submitted: { label: "ĐÃ NỘP", className: "border-sky-200 bg-sky-50 text-sky-900" },
  under_review: { label: "ĐANG CHỜ DUYỆT", className: "border-sky-200 bg-sky-50 text-sky-900" },
  revision_required: { label: "CẦN CHỈNH SỬA LẠI", className: "border-amber-200 bg-amber-50 text-amber-900" },
  approved: { label: "ĐÃ ĐƯỢC GIẢNG VIÊN PHÊ DUYỆT", className: "border-emerald-200 bg-emerald-50 text-emerald-800" },
  rejected: { label: "BỊ TỪ CHỐI", className: "border-red-200 bg-red-50 text-red-800" },
};
