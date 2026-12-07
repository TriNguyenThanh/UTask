import { AiChatShell } from "@/features/ai-assistant/components/AiChatShell";
import { useAiPresentationContext } from "@/features/ai-assistant/hooks/useAiPresentation";

/**
 * Cột cố định bên phải (gắn cạnh, từ 1536px). Là ô lưới thứ ba của `AuthenticatedLayout` (layout thêm cột
 * `25rem` khi cột đang mở), đẩy nội dung thay vì chồng lên; không bẫy focus nên sidebar và trang vẫn dùng được.
 */
export function AiChatDock() {
  const { isOpen } = useAiPresentationContext();
  if (!isOpen) return null;
  return (
    <aside
      aria-label="Trợ lý UTask"
      data-ai-surface="column"
      className="relative z-20 flex min-h-0 min-w-0 flex-col overflow-hidden border-l bg-card"
    >
      <AiChatShell nonModal />
    </aside>
  );
}
