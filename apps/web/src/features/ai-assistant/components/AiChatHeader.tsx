import { PanelRight, PictureInPicture2, Sparkles, X } from "lucide-react";
import { useEffect, useRef, type ElementType } from "react";

import { Button } from "@/components/ui/button";
import { AiConversationMenu } from "@/features/ai-assistant/components/AiConversationMenu";
import { useAiPresentationContext } from "@/features/ai-assistant/hooks/useAiPresentation";

/** `TitleComponent` là `SheetTitle` khi khung là Radix Dialog (để có tên trợ năng đúng), mặc định là `h2`. */
export function AiChatHeader({ TitleComponent = "h2" }: Readonly<{ TitleComponent?: ElementType }>) {
  const presentation = useAiPresentationContext();
  const modeToggleRef = useRef<HTMLButtonElement>(null);
  const { takeModeToggleFocus } = presentation;

  // Đổi chế độ dựng lại khung; trả focus về đúng nút vừa bấm để người dùng bàn phím không mất vị trí.
  useEffect(() => {
    if (takeModeToggleFocus()) modeToggleRef.current?.focus();
  }, [takeModeToggleFocus]);

  const floating = presentation.mode === "floating";
  const canChooseMode = presentation.surface !== "fullscreen";

  return (
    <header className="flex shrink-0 items-center gap-2 border-b px-4 py-2">
      <Sparkles className="size-4 shrink-0 text-primary" aria-hidden="true" />
      <TitleComponent className="min-w-0 flex-1 truncate text-sm font-semibold text-foreground">Trợ lý UTask</TitleComponent>
      <AiConversationMenu />
      {canChooseMode ? (
        <Button
          ref={modeToggleRef}
          type="button"
          variant="ghost"
          size="icon"
          className="size-[var(--control-height)]"
          aria-label={floating ? "Gắn trợ lý vào cạnh phải" : "Chuyển trợ lý thành cửa sổ nổi"}
          onClick={() => presentation.setMode(floating ? "docked" : "floating")}
        >
          {floating ? <PanelRight aria-hidden="true" /> : <PictureInPicture2 aria-hidden="true" />}
        </Button>
      ) : null}
      <Button
        type="button"
        variant="ghost"
        size="icon"
        className="size-[var(--control-height)]"
        aria-label="Đóng trợ lý"
        onClick={() => void presentation.requestClose()}
      >
        <X aria-hidden="true" />
      </Button>
    </header>
  );
}
