import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { AiChatShell } from "@/features/ai-assistant/components/AiChatShell";
import { useAiPresentationContext } from "@/features/ai-assistant/hooks/useAiPresentation";
import { cn } from "@/lib/utils";

/**
 * Khung modal dùng chung cho lớp phủ phải 25rem (gắn cạnh, 1024–1535px) và toàn màn hình (dưới 1024px).
 * Luôn được dựng sau lần mở đầu để hiệu ứng đóng chạy; `onCloseAutoFocus` là tín hiệu duy nhất cho biết bẫy
 * focus đã nhả (promise của `requestClose` dựa vào đây, không dò phần tử bảo vệ focus của Radix vì nó dùng chung).
 */
export function AiChatSheet() {
  const presentation = useAiPresentationContext();
  const fullscreen = presentation.surface === "fullscreen";
  return (
    <Sheet
      open={presentation.isOpen}
      onOpenChange={(open) => {
        if (!open) void presentation.requestClose();
      }}
    >
      <SheetContent
        side="right"
        showCloseButton={false}
        aria-describedby={undefined}
        data-ai-surface={presentation.surface}
        className={cn("gap-0 p-0", fullscreen ? "w-full sm:max-w-none" : "w-[25rem] max-w-full sm:max-w-[25rem]")}
        onCloseAutoFocus={(event) => {
          // Focus do `reportSurfaceClosed` quyết định: nút mở chat, hoặc trang đích khi đóng để điều hướng.
          event.preventDefault();
          presentation.reportSurfaceClosed();
        }}
      >
        <AiChatShell TitleComponent={SheetTitle} />
      </SheetContent>
    </Sheet>
  );
}
