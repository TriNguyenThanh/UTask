import { ArrowDown, RotateCcw } from "lucide-react";
import { useLayoutEffect, useRef, useState, type UIEvent } from "react";

import { Button } from "@/components/ui/button";
import { AiChoiceMessage } from "@/features/ai-assistant/components/AiChoiceMessage";
import { AiParagraphs } from "@/features/ai-assistant/components/AiParagraphs";
import { NavigationActionCard } from "@/features/ai-assistant/components/NavigationActionCard";
import { NavigationFailureMessage } from "@/features/ai-assistant/components/NavigationFailureMessage";
import { useAiChatContext } from "@/features/ai-assistant/hooks/useAiChat";
import { getQuickSuggestions } from "@/features/ai-assistant/mocks/chatFixtures";
import type { AiMessage } from "@/features/ai-assistant/types";
import { useAuth } from "@/features/auth/AuthProvider";
import { canUseTeacherSpace } from "@/features/auth/utils";
import { isRealService } from "@/lib/config/services";

/** Cách đáy tối đa bao nhiêu px thì coi là "đang đọc ở cuối": khi đó tin mới tự cuộn xuống. */
const NEAR_BOTTOM_PX = 80;

function distanceFromBottom(element: HTMLElement) {
  return element.scrollHeight - element.scrollTop - element.clientHeight;
}

function scrollToBottom(element: HTMLElement | null) {
  if (element) element.scrollTop = element.scrollHeight;
}

function MessageBubble({ message, busy, onRetry }: Readonly<{ message: AiMessage; busy: boolean; onRetry: (id: string) => void }>) {
  if (message.role === "system") {
    return <p className="text-center text-xs text-muted-foreground">{message.text}</p>;
  }
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] space-y-2 rounded-2xl rounded-br-sm bg-primary px-3 py-2 text-sm leading-6 text-primary-foreground">
          <span className="sr-only">Bạn: </span>
          <AiParagraphs text={message.text} />
        </div>
      </div>
    );
  }
  if (message.kind === "error") {
    return (
      <div className="flex justify-start">
        <div className="max-w-[85%] space-y-2 rounded-2xl rounded-bl-sm border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm leading-6 text-foreground">
          <span className="sr-only">Trợ lý: </span>
          <AiParagraphs text={message.text} />
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="min-h-[var(--control-height)]"
            disabled={busy}
            onClick={() => onRetry(message.id)}
          >
            <RotateCcw aria-hidden="true" />
            Thử lại
          </Button>
        </div>
      </div>
    );
  }
  if (message.kind === "navigation") return <NavigationActionCard message={message} />;
  if (message.kind === "navigationFailure") return <NavigationFailureMessage message={message} />;
  if (message.kind === "choice") return <AiChoiceMessage message={message} />;
  return (
    <div className="flex justify-start">
      <div className="max-w-[85%] space-y-2 rounded-2xl rounded-bl-sm bg-muted px-3 py-2 text-sm leading-6 text-foreground">
        <span className="sr-only">Trợ lý: </span>
        <AiParagraphs text={message.text} />
      </div>
    </div>
  );
}

function EmptyState() {
  const { context, submit, isBusy } = useAiChatContext();
  const { user } = useAuth();
  return (
    <div className="flex flex-1 flex-col justify-center gap-4 text-center">
      <div className="space-y-1">
        <p className="text-sm font-medium text-foreground">Chưa có tin nhắn nào</p>
        <p className="text-sm text-muted-foreground">
          Bạn có thể hỏi trợ lý ngay bên dưới hoặc nhờ trợ lý mở giúp một trang. Đây là bản thử nghiệm nên trợ lý chỉ trả lời theo các
          mẫu có sẵn.
        </p>
      </div>
      <ul className="flex flex-col items-stretch gap-2" aria-label="Gợi ý câu hỏi">
        {getQuickSuggestions(context, { canUseTeacherSpace: canUseTeacherSpace(user), workEnabled: isRealService("work") }).map((suggestion) => (
          <li key={suggestion} className="flex">
            <Button
              type="button"
              variant="outline"
              className="min-h-[var(--control-height)] flex-1 justify-start whitespace-normal text-left"
              disabled={isBusy}
              onClick={() => submit(suggestion)}
            >
              {suggestion}
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Danh sách tin nhắn của hội thoại đang mở. Tự cuộn xuống khi tin mới tới **chỉ khi** người dùng đang ở gần
 * đáy (≤ 80px) hoặc chính họ vừa gửi; ngược lại giữ nguyên chỗ đang đọc và hiện nút "Có tin nhắn mới".
 */
export function AiMessageList() {
  const { activeConversation, isBusy, retry } = useAiChatContext();
  const scrollRef = useRef<HTMLDivElement>(null);
  const nearBottomRef = useRef(true);
  const shownConversationRef = useRef<string | null>(null);
  const shownLastIdRef = useRef<string | undefined>(undefined);
  const [hasUnseen, setHasUnseen] = useState(false);

  const { messages } = activeConversation;
  const lastId = messages.at(-1)?.id;
  const lastRole = messages.at(-1)?.role;

  useLayoutEffect(() => {
    const switched = shownConversationRef.current !== activeConversation.id;
    const grew = lastId !== shownLastIdRef.current;
    shownConversationRef.current = activeConversation.id;
    shownLastIdRef.current = lastId;

    if (switched || (grew && lastRole === "user") || nearBottomRef.current) {
      nearBottomRef.current = true;
      scrollToBottom(scrollRef.current);
      setHasUnseen(false);
    } else if (grew) {
      setHasUnseen(true);
    }
  }, [activeConversation.id, lastId, lastRole, isBusy]);

  function handleScroll(event: UIEvent<HTMLDivElement>) {
    const near = distanceFromBottom(event.currentTarget) <= NEAR_BOTTOM_PX;
    nearBottomRef.current = near;
    if (near) setHasUnseen(false);
  }

  function showLatest() {
    nearBottomRef.current = true;
    scrollToBottom(scrollRef.current);
    setHasUnseen(false);
  }

  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <div
        ref={scrollRef}
        role="region"
        aria-label="Nội dung hội thoại"
        // Vùng cuộn được phải focus được bằng bàn phím để người dùng đọc lại tin cũ.
        tabIndex={0}
        className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
        onScroll={handleScroll}
      >
        {messages.length === 0 && !isBusy ? (
          <EmptyState />
        ) : (
          <>
            {messages.map((message) => (
              <MessageBubble key={message.id} message={message} busy={isBusy} onRetry={retry} />
            ))}
            {isBusy ? (
              <div className="flex justify-start" aria-hidden="true">
                <div className="rounded-2xl rounded-bl-sm bg-muted px-3 py-2 text-sm text-muted-foreground motion-safe:animate-pulse">
                  Đang soạn trả lời…
                </div>
              </div>
            ) : null}
          </>
        )}
      </div>
      {hasUnseen ? (
        <Button
          type="button"
          size="sm"
          className="absolute bottom-3 left-1/2 min-h-[var(--control-height)] -translate-x-1/2 rounded-full shadow-md"
          onClick={showLatest}
        >
          <ArrowDown aria-hidden="true" />
          Có tin nhắn mới
        </Button>
      ) : null}
    </div>
  );
}
