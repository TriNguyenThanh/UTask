import { lazy, Suspense, useEffect } from "react";

import { AiChatLauncher } from "@/features/ai-assistant/components/AiChatLauncher";
import { AiChatContext, useAiChat } from "@/features/ai-assistant/hooks/useAiChat";
import { AiPresentationContext, type AiPresentation } from "@/features/ai-assistant/hooks/useAiPresentation";

const AiChatSurface = lazy(() => import("@/features/ai-assistant/components/AiChatSurface"));

/** Có hộp thoại Radix nào đang mở (kể cả khung chat dạng modal) hay không. */
function hasOpenModalDialog(): boolean {
  return document.querySelector('[role="dialog"][data-state="open"], [role="alertdialog"][data-state="open"]') !== null;
}

/**
 * Điểm gắn duy nhất của trợ lý, đặt trong `AuthenticatedLayout` ngoài `<Outlet />` nên không bị unmount khi
 * đổi route. Trạng thái trình bày (`presentation`) do layout giữ vì layout cần biết khi nào dành cột bên phải.
 */
export function AiAssistantMount({ presentation }: Readonly<{ presentation: AiPresentation }>) {
  const { isOpen, hasOpened, open, toggle, launcherRef } = presentation;
  // Hội thoại sống ở đây (trên `<Outlet />`, ngoài khung chat) nên không mất khi đổi route hay đổi dạng hiển thị.
  const chat = useAiChat();

  // Alt+Shift+A mở/đóng. Dùng `code` vì trên macOS Option+Shift+A cho ra ký tự khác với `key`.
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.defaultPrevented || event.repeat || event.ctrlKey || event.metaKey) return;
      if (!event.altKey || !event.shiftKey || event.code !== "KeyA") return;
      // Không mở chat đè lên hộp thoại khác đang mở; đóng thì luôn được.
      if (!isOpen && hasOpenModalDialog()) return;
      event.preventDefault();
      toggle();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, toggle]);

  return (
    <AiPresentationContext.Provider value={presentation}>
      <AiChatContext.Provider value={chat}>
        {isOpen ? null : <AiChatLauncher ref={launcherRef} onOpen={open} />}
        {hasOpened ? (
          // Cột đã được layout dành chỗ ngay khi mở: giữ nền cột trong lúc nạp thân chat để không thấy ô trống.
          <Suspense fallback={isOpen && presentation.surface === "column" ? <div aria-hidden="true" className="border-l bg-card" /> : null}>
            <AiChatSurface />
          </Suspense>
        ) : null}
      </AiChatContext.Provider>
    </AiPresentationContext.Provider>
  );
}
