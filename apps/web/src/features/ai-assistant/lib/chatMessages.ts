import type { ReadyResolution } from "@/features/ai-assistant/navigation/resolver";
import type { AiMessage, ChoiceOption, NavigationIntent } from "@/features/ai-assistant/types";

/** Dựng các loại tin nhắn của trợ lý. Id và thời điểm sinh tại đây, còn reducer chỉ nhận tin đã dựng sẵn. */
export function assistantText(text: string): AiMessage {
  return { id: crypto.randomUUID(), role: "assistant", kind: "text", text, at: new Date().toISOString() };
}

/** Thẻ "Đi đến": chỉ lưu ý định (kèm mã đã xác minh), không lưu kết quả đã giải; bấm thì giải lại quyền (kế hoạch mục 5.6). */
export function navigationCard(text: string, target: ReadyResolution, intent: NavigationIntent): AiMessage {
  const pinnedIntent: NavigationIntent = { ...intent, rawParams: { ...intent.rawParams, ...target.pinned } };
  return { id: crypto.randomUUID(), role: "assistant", kind: "navigation", text, intent: pinnedIntent, at: new Date().toISOString() };
}

/** Dòng trạng thái của hệ thống chen giữa hội thoại (không phải lời trợ lý). */
export function systemStatus(text: string): AiMessage {
  return { id: crypto.randomUUID(), role: "system", kind: "status", text, at: new Date().toISOString() };
}

/** Danh sách lựa chọn khi có nhiều dự án/lớp trùng tên. Mỗi lựa chọn mang ý định đã đóng mã đã xác minh. */
export function choiceMessage(text: string, options: ChoiceOption[]): AiMessage {
  return { id: crypto.randomUUID(), role: "assistant", kind: "choice", text, options, at: new Date().toISOString() };
}

export function foundMessage(target: ReadyResolution): string {
  return `Mình tìm thấy ${target.displayLabel}. Bạn bấm "Đi đến" để mở.`;
}

export function openingMessage(target: ReadyResolution): string {
  return `Đang mở ${target.displayLabel}.`;
}

/** Câu đọc to cho vùng `role="status"`: tin có nút bấm đọc kèm tên các lựa chọn. */
export function announcementOf(message: AiMessage): string {
  if (message.kind === "choice") return `${message.text} ${message.options.map((option) => option.label).join(", ")}`;
  return message.text;
}
