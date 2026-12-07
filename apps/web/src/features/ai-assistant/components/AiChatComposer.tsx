import { Send } from "lucide-react";
import { useId, useLayoutEffect, useRef, type FormEvent, type KeyboardEvent } from "react";

import { Button } from "@/components/ui/button";
import { useAiChatContext } from "@/features/ai-assistant/hooks/useAiChat";

const MAX_LENGTH = 2000;

/**
 * Ô nhập câu hỏi. `Enter` gửi, `Shift+Enter` xuống dòng; cao tối đa 6 dòng (6 × 24px + đệm + viền = 162px) rồi cuộn.
 * Ô nhập vẫn gõ được khi trợ lý đang soạn trả lời; chỉ việc gửi bị chặn cho tới khi có kết quả.
 */
export function AiChatComposer() {
  const { draft, setDraft, submit, isBusy } = useAiChatContext();
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const hintId = useId();
  const canSend = !isBusy && draft.trim().length > 0;

  // Co giãn theo nội dung. `scrollHeight` không tính viền mà ô dùng `box-sizing: border-box`, nên cộng phần viền vào.
  useLayoutEffect(() => {
    const element = textareaRef.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${element.scrollHeight + element.offsetHeight - element.clientHeight}px`;
  }, [draft]);

  function send() {
    if (canSend && submit(draft)) setDraft("");
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    send();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey) return;
    // Bộ gõ tiếng Việt (Telex/VNI) dùng Enter để chốt từ đang gõ: không coi đó là lệnh gửi.
    if (event.nativeEvent.isComposing) return;
    event.preventDefault();
    send();
  }

  return (
    <form onSubmit={handleSubmit} className="shrink-0 border-t p-3">
      <div className="flex items-end gap-2">
        <textarea
          ref={textareaRef}
          value={draft}
          rows={1}
          maxLength={MAX_LENGTH}
          aria-label="Nội dung câu hỏi"
          aria-describedby={hintId}
          placeholder="Nhập câu hỏi cho trợ lý"
          className="max-h-[10.125rem] min-h-[var(--control-height)] min-w-0 flex-1 resize-none rounded-md border border-input bg-transparent px-3 py-2 text-sm leading-6 outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30"
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
        />
        <Button
          type="submit"
          size="icon"
          className="size-[var(--control-height)]"
          aria-label="Gửi câu hỏi"
          disabled={!canSend}
        >
          <Send aria-hidden="true" />
        </Button>
      </div>
      <p id={hintId} className="mt-2 text-xs text-muted-foreground">
        Enter để gửi, Shift+Enter để xuống dòng.
      </p>
    </form>
  );
}
