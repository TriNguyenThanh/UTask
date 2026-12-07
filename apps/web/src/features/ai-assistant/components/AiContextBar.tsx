import { MapPin } from "lucide-react";

import { useAiChatContext } from "@/features/ai-assistant/hooks/useAiChat";

/** Cho người dùng biết trợ lý đang hiểu họ ở trang nào. Chỉ là nhãn: không bấm được, không đổi trang. */
export function AiContextBar() {
  const { context } = useAiChatContext();
  return (
    <p className="flex shrink-0 items-center gap-2 border-b bg-muted/40 px-4 py-2 text-xs text-muted-foreground">
      <MapPin className="size-3.5 shrink-0" aria-hidden="true" />
      <span className="min-w-0 truncate">
        Bạn đang ở: <span className="font-medium text-foreground">{context.displayLabel}</span>
      </span>
    </p>
  );
}
