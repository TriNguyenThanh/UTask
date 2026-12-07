import type { FocusTargetId } from "@/features/ai-assistant/navigation/destinations";

/**
 * Danh sách cứng các khu vực trợ lý được phép đưa người dùng tới (kế hoạch mục 7.2). Giá trị là `id` thật của phần tử trên
 * trang `/projects/:projectId/info`; thêm mục mới nghĩa là thêm `id` + `tabIndex={-1}` trong trang và điều kiện hiển thị ở resolver.
 */
export const FOCUS_TARGET_ELEMENT_IDS: Readonly<Record<FocusTargetId, string>> = {
  "project-overview": "project-overview",
  "project-members": "project-members",
  "project-archive": "project-archive",
  "project-risk": "project-risk",
};

export function isFocusTargetId(value: unknown): value is FocusTargetId {
  return typeof value === "string" && Object.hasOwn(FOCUS_TARGET_ELEMENT_IDS, value);
}
