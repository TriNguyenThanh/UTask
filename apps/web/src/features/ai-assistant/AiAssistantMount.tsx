import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";

import { AiChatLauncher } from "@/features/ai-assistant/components/AiChatLauncher";
import { AiCourseDirectory } from "@/features/ai-assistant/data/AiCourseDirectory";
import { AiProjectDirectory } from "@/features/ai-assistant/data/AiProjectDirectory";
import { AiChatContext, useAiChat } from "@/features/ai-assistant/hooks/useAiChat";
import { useAiFocusWatcher } from "@/features/ai-assistant/hooks/useAiFocusWatcher";
import { useAiNavigation } from "@/features/ai-assistant/hooks/useAiNavigation";
import { subscribeDestinationFailure } from "@/features/ai-assistant/navigation/destinationFailure";
import { AiPresentationContext, type AiPresentation } from "@/features/ai-assistant/hooks/useAiPresentation";
import { useAuth } from "@/features/auth/AuthProvider";
import { canUseTeacherSpace } from "@/features/auth/utils";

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
  const user = useAuth().user;
  const navigation = useAiNavigation(presentation);
  // Hội thoại sống ở đây (trên `<Outlet />`, ngoài khung chat) nên không mất khi đổi route hay đổi dạng hiển thị.
  const chat = useAiChat(navigation);
  // Tin báo của watcher cũng được đọc ra khi khung đã đóng; trả lời của trợ lý thì không (chúng chờ trong hội thoại).
  const [notice, setNotice] = useState("");
  const isOpenRef = useRef(isOpen);
  const chatNotify = chat.notify;
  const notify = useCallback(
    (text: string) => {
      if (!isOpenRef.current) setNotice(text);
      chatNotify(text);
    },
    [chatNotify],
  );
  // Sau khi trợ lý đổi route kèm khu vực đích: chờ, cuộn, focus và báo lại trong hội thoại nếu không tới được.
  useAiFocusWatcher(notify);
  // Mở lại khung thì vùng trong khung đảm nhiệm; xóa để lần đóng sau không đọc lại tin cũ.
  useEffect(() => {
    isOpenRef.current = isOpen;
    if (isOpen) setNotice("");
  }, [isOpen]);
  // Trang đích của lần điều hướng vừa rồi không tải được (404/403/lỗi tải): báo vào hội thoại kèm nút "Thử lại" và nút quay về danh sách.
  const { claimFailure } = navigation;
  const { reportNavigationFailure } = chat;
  useEffect(
    () =>
      subscribeDestinationFailure((failure) => {
        const claimed = claimFailure(failure.pathname);
        if (!claimed) return;
        const text = reportNavigationFailure(failure, claimed.intent, claimed.retried);
        if (!isOpenRef.current) setNotice(text);
      }),
    [claimFailure, reportNavigationFailure],
  );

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
        {/* Danh sách dự án/lớp chỉ được nạp khi khung chat đang mở và chỉ cho người có quyền dùng, để chat đóng không tốn yêu cầu mạng. */}
        {isOpen && user ? <AiProjectDirectory key={user.id} /> : null}
        {isOpen && canUseTeacherSpace(user) ? <AiCourseDirectory key={user?.id} /> : null}
        {isOpen ? null : <AiChatLauncher ref={launcherRef} onOpen={open} />}
        {hasOpened ? (
          // Cột đã được layout dành chỗ ngay khi mở: giữ nền cột trong lúc nạp thân chat để không thấy ô trống.
          <Suspense fallback={isOpen && presentation.surface === "column" ? <div aria-hidden="true" className="border-l bg-card" /> : null}>
            <AiChatSurface />
          </Suspense>
        ) : null}
        {/* Khung đóng thì vùng thông báo trong khung không còn: giữ một vùng ở đây để tin báo của watcher vẫn được đọc ra. Chưa mở chat lần nào thì không có gì để báo. */}
        {hasOpened && !isOpen ? (
          <div role="status" aria-atomic="true" className="sr-only">
            {notice}
          </div>
        ) : null}
      </AiChatContext.Provider>
    </AiPresentationContext.Provider>
  );
}
