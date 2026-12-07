import { ArrowLeft, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { AiParagraphs } from "@/features/ai-assistant/components/AiParagraphs";
import { useAiChatContext } from "@/features/ai-assistant/hooks/useAiChat";
import type { AiMessage } from "@/features/ai-assistant/types";

type NavigationFailure = Extract<AiMessage, { kind: "navigationFailure" }>;

/** Tin báo trang vừa mở không tải được nội dung (kế hoạch mục 7.6): "Thử lại" dùng được một lần, "Về danh sách" luôn dùng được. */
export function NavigationFailureMessage({ message }: Readonly<{ message: NavigationFailure }>) {
  const { activate, retryNavigation } = useAiChatContext();
  const isTeacherArea = message.intent.destinationId.startsWith("teacher");

  return (
    <div className="flex justify-start">
      <div className="max-w-[85%] space-y-2 rounded-2xl rounded-bl-sm border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm leading-6 text-foreground">
        <span className="sr-only">Trợ lý: </span>
        <AiParagraphs text={message.text} />
        <div className="flex flex-wrap gap-2">
          {message.canRetry ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="min-h-[var(--control-height)]"
              onClick={() => retryNavigation(message.id)}
            >
              <RotateCcw aria-hidden="true" />
              Thử lại
            </Button>
          ) : null}
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="min-h-[var(--control-height)]"
            onClick={() => activate({ destinationId: isTeacherArea ? "teacherCourses" : "projects", rawParams: {} })}
          >
            <ArrowLeft aria-hidden="true" />
            {isTeacherArea ? "Về danh sách lớp" : "Về danh sách dự án"}
          </Button>
        </div>
      </div>
    </div>
  );
}
