import { useEffect, useRef, type ElementType, type KeyboardEvent } from "react";

import { AiChatHeader } from "@/features/ai-assistant/components/AiChatHeader";
import { useAiPresentationContext } from "@/features/ai-assistant/hooks/useAiPresentation";
import { cn } from "@/lib/utils";

/**
 * Khung chung của mọi dạng hiển thị: tiêu đề + thân.
 *
 * Khung modal (Radix Dialog) tự lo `Esc` và focus đầu vào. Cột và cửa sổ nổi (`nonModal`) không có Radix nên
 * khung tự làm hai việc đó: `Esc` đóng khi focus đang nằm trong khung, và khi vừa mở thì chuyển focus vào
 * khung (nút mở chat đã biến mất, nếu không thì focus rơi về `body` và người dùng bàn phím phải Tab qua cả trang).
 */
export function AiChatShell({
  TitleComponent,
  nonModal = false,
  className,
}: Readonly<{ TitleComponent?: ElementType; nonModal?: boolean; className?: string }>) {
  const presentation = useAiPresentationContext();
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!nonModal) return;
    const root = rootRef.current;
    // Đổi chế độ đã trả focus về nút đổi chế độ bên trong khung: không giành lại.
    if (!root || root.contains(document.activeElement)) return;
    root.focus();
  }, [nonModal]);

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (!nonModal || event.key !== "Escape" || event.defaultPrevented) return;
    // Sự kiện React nổi lên qua portal (menu, popover): chỉ nhận `Esc` bắt đầu từ chính trong khung chat.
    if (!event.currentTarget.contains(event.target as Node)) return;
    event.stopPropagation();
    void presentation.requestClose();
  }

  return (
    <div
      ref={rootRef}
      tabIndex={nonModal ? -1 : undefined}
      className={cn("flex h-full min-h-0 flex-col bg-card text-card-foreground outline-none", className)}
      onKeyDown={handleKeyDown}
    >
      <AiChatHeader TitleComponent={TitleComponent} />
      <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-1 p-6 text-center">
        <p className="text-sm font-medium text-foreground">Chưa có tin nhắn nào</p>
        <p className="text-sm text-muted-foreground">Hội thoại với trợ lý sẽ hiện ở đây.</p>
      </div>
    </div>
  );
}
