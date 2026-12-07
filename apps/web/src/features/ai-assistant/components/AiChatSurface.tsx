import { AiChatBubble } from "@/features/ai-assistant/components/AiChatBubble";
import { AiChatDock } from "@/features/ai-assistant/components/AiChatDock";
import { AiChatSheet } from "@/features/ai-assistant/components/AiChatSheet";
import { useAiPresentationContext } from "@/features/ai-assistant/hooks/useAiPresentation";

/** Điểm vào được nạp lười: chọn đúng dạng hiển thị theo `surface`. */
export default function AiChatSurface() {
  const { surface } = useAiPresentationContext();
  if (surface === "column") return <AiChatDock />;
  if (surface === "bubble") return <AiChatBubble />;
  return <AiChatSheet />;
}
