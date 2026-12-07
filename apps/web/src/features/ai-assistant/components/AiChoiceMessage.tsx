import { useState } from "react";

import { Button } from "@/components/ui/button";
import { AiParagraphs } from "@/features/ai-assistant/components/AiParagraphs";
import { useAiChatContext } from "@/features/ai-assistant/hooks/useAiChat";
import type { AiMessage } from "@/features/ai-assistant/types";

type ChoiceMessageData = Extract<AiMessage, { kind: "choice" }>;

/** Danh sách lựa chọn khi có nhiều dự án/lớp trùng tên. Chọn một mục thì khóa cả danh sách để không mở hai nơi. */
export function AiChoiceMessage({ message }: Readonly<{ message: ChoiceMessageData }>) {
  const { activate } = useAiChatContext();
  const [chosen, setChosen] = useState(false);

  return (
    <div className="flex justify-start">
      <div className="max-w-[85%] space-y-2 rounded-2xl rounded-bl-sm bg-muted px-3 py-2 text-sm leading-6 text-foreground">
        <span className="sr-only">Trợ lý: </span>
        <AiParagraphs text={message.text} />
        <ul className="flex flex-col items-stretch gap-2" aria-label="Các lựa chọn">
          {message.options.map((option) => (
            <li key={option.intent.rawParams.projectId ?? option.intent.rawParams.courseId ?? option.label} className="flex">
              {/* `aria-disabled` thay cho `disabled` để nút đang giữ focus không làm focus rơi về đầu trang. */}
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="min-h-[var(--control-height)] flex-1 justify-start whitespace-normal text-left aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
                aria-disabled={chosen}
                onClick={() => {
                  if (chosen) return;
                  setChosen(true);
                  activate(option.intent);
                }}
              >
                {option.label}
              </Button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
