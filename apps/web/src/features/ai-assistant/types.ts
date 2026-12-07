/** Chế độ hiển thị người dùng chọn; chỉ giá trị này được lưu trong `localStorage`. */
export type AiMode = "docked" | "floating";

/**
 * Cách khung chat thực sự được vẽ, suy từ chế độ và bề rộng cửa sổ (kế hoạch mục 3.1):
 * - `column`: cột cố định bên phải, đẩy nội dung (gắn cạnh, từ 1536px);
 * - `overlay`: lớp phủ phải 25rem + nền mờ (gắn cạnh, 1024–1535px);
 * - `bubble`: cửa sổ nổi góc phải dưới (bong bóng, từ 1024px);
 * - `fullscreen`: toàn màn hình (dưới 1024px, cả hai chế độ).
 */
export type AiSurface = "column" | "overlay" | "bubble" | "fullscreen";

/**
 * Tin nhắn trong hội thoại. Mỗi loại có `kind` riêng để giao diện chọn cách vẽ mà không phải đoán từ văn bản.
 * Nội dung trả lời có thể gồm nhiều đoạn, ngăn cách bằng dòng trống.
 */
export type AiMessage =
  | { id: string; role: "user"; kind: "text"; text: string; at: string }
  | { id: string; role: "assistant"; kind: "text"; text: string; at: string }
  | { id: string; role: "assistant"; kind: "error"; text: string; retryOf: string; at: string }
  | { id: string; role: "system"; kind: "status"; text: string; at: string };

export interface AiConversation {
  id: string;
  title: string;
  messages: AiMessage[];
  createdAt: string;
}

/**
 * Trạng thái hội thoại trong phiên (không lưu xuống đâu cả, mất khi tải lại trang).
 * `pending` ghi phiếu yêu cầu đang sống của từng hội thoại: chỉ kết quả mang đúng `requestId` này mới được ghi.
 * `announcement` là câu đầy đủ cho vùng `role="status"`, chỉ liên quan tới hội thoại đang mở.
 */
export interface AiChatState {
  userId: string | null;
  conversations: AiConversation[];
  activeId: string;
  pending: Record<string, string | undefined>;
  announcement: string;
}
