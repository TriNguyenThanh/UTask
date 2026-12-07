import type { DestinationId, FocusTargetId } from "@/features/ai-assistant/navigation/destinations";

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
 * Ý định điều hướng ở dạng thô. `rawParams` chỉ gồm giá trị người dùng nói ("project": "current" hoặc một tên, "course", "issueKey")
 * hoặc mã mà resolver đã xác minh rồi mới đóng vào thẻ ("projectId", "courseId"). Không có đường dẫn, không có URL:
 * đường dẫn chỉ do registry dựng sau khi `resolveDestination` cho phép.
 */
export interface NavigationIntent {
  destinationId: DestinationId;
  rawParams: Readonly<Record<string, string>>;
  focusTarget?: FocusTargetId;
}

export interface ChoiceOption {
  label: string;
  intent: NavigationIntent;
}

/**
 * Tin nhắn trong hội thoại. Mỗi loại có `kind` riêng để giao diện chọn cách vẽ mà không phải đoán từ văn bản.
 * Nội dung trả lời có thể gồm nhiều đoạn, ngăn cách bằng dòng trống.
 */
export type AiMessage =
  | { id: string; role: "user"; kind: "text"; text: string; at: string }
  | { id: string; role: "assistant"; kind: "text"; text: string; at: string }
  | { id: string; role: "assistant"; kind: "navigation"; text: string; intent: NavigationIntent; at: string }
  | { id: string; role: "assistant"; kind: "choice"; text: string; options: ChoiceOption[]; at: string }
  | { id: string; role: "assistant"; kind: "error"; text: string; retryOf: string; at: string }
  | {
      id: string;
      role: "assistant";
      kind: "navigationFailure";
      text: string;
      /** Trang đã mở nhưng không tải được; `pathname` để "Thử lại" biết người dùng còn đứng ở đó không. */
      pathname: string;
      intent: NavigationIntent;
      /** `false` khi đã thử lại một lần (kế hoạch mục 7.6: tối đa 1 lần cho mỗi yêu cầu). */
      canRetry: boolean;
      at: string;
    }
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
