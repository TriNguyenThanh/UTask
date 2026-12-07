import { Sparkles } from "lucide-react";
import { forwardRef } from "react";

import { Button } from "@/components/ui/button";

export const AI_SHORTCUT_LABEL = "Alt+Shift+A";

/** Nút nổi mở trợ lý; chỉ hiện khi khung chat đóng. Nằm dưới dialog Radix (`z-40` < `z-50`). */
export const AiChatLauncher = forwardRef<HTMLButtonElement, { onOpen: () => void }>(function AiChatLauncher(
  { onOpen },
  ref,
) {
  return (
    <Button
      ref={ref}
      type="button"
      onClick={onOpen}
      aria-label="Mở trợ lý UTask"
      aria-keyshortcuts="Alt+Shift+A"
      title={`Trợ lý UTask (${AI_SHORTCUT_LABEL})`}
      className="fixed right-4 bottom-4 z-40 size-12 min-h-[var(--control-height)] rounded-full shadow-lg"
    >
      <Sparkles className="size-5" aria-hidden="true" />
    </Button>
  );
});
