import { ArrowRight } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { AiParagraphs } from "@/features/ai-assistant/components/AiParagraphs";
import { useAiChatContext } from "@/features/ai-assistant/hooks/useAiChat";
import type { AiMessage } from "@/features/ai-assistant/types";

type NavigationMessage = Extract<AiMessage, { kind: "navigation" }>;

/**
 * Thẻ "Đi đến" của trợ lý. Bấm thì giải lại quyền với ngữ cảnh hiện tại (không dùng kết quả cũ): nếu quyền hoặc dữ liệu đã đổi,
 * trang không đổi, hội thoại nhận câu giải thích và nút bị vô hiệu để không bấm lặp.
 */
export function NavigationActionCard({ message }: Readonly<{ message: NavigationMessage }>) {
  const { activate } = useAiChatContext();
  const [blocked, setBlocked] = useState(false);

  return (
    <div className="flex justify-start">
      <div className="max-w-[85%] space-y-2 rounded-2xl rounded-bl-sm bg-muted px-3 py-2 text-sm leading-6 text-foreground">
        <span className="sr-only">Trợ lý: </span>
        <AiParagraphs text={message.text} />
        {/* `aria-disabled` thay cho `disabled` để nút đang giữ focus không làm focus rơi về đầu trang khi bị từ chối. */}
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="min-h-[var(--control-height)] aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
          aria-disabled={blocked}
          onClick={() => {
            if (blocked) return;
            if (activate(message.intent).status !== "ready") setBlocked(true);
          }}
        >
          Đi đến
          <ArrowRight aria-hidden="true" />
        </Button>
      </div>
    </div>
  );
}
