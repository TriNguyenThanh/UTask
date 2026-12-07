import { AiChatShell } from "@/features/ai-assistant/components/AiChatShell";
import { useAiPresentationContext } from "@/features/ai-assistant/hooks/useAiPresentation";

/** Cửa sổ nổi góc phải dưới (bong bóng, từ 1024px). Không modal: trang phía sau vẫn tương tác được. */
export function AiChatBubble() {
  const { isOpen } = useAiPresentationContext();
  if (!isOpen) return null;
  return (
    <section
      aria-label="Trợ lý UTask"
      data-ai-surface="bubble"
      className="fixed right-4 bottom-4 z-40 flex h-[min(35rem,calc(100svh-2rem))] w-[min(23.75rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-xl border bg-card shadow-xl motion-safe:animate-in motion-safe:fade-in-0 motion-safe:slide-in-from-bottom-2"
    >
      <AiChatShell nonModal />
    </section>
  );
}
