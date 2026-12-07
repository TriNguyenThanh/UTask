import { History, Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useAiChatContext } from "@/features/ai-assistant/hooks/useAiChat";

const ITEM_CLASS = "min-h-[var(--control-height)]";

/** Tạo hội thoại mới, chuyển qua lại hoặc xóa hội thoại đang mở. Các hội thoại chỉ tồn tại trong phiên này. */
export function AiConversationMenu() {
  const { conversations, activeConversation, newConversation, switchConversation, deleteConversation } = useAiChatContext();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button type="button" variant="ghost" size="icon" className="size-[var(--control-height)]" aria-label="Các hội thoại">
          <History aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuItem className={ITEM_CLASS} onSelect={newConversation}>
          <Plus aria-hidden="true" />
          Hội thoại mới
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuLabel>Hội thoại trong phiên này</DropdownMenuLabel>
        <DropdownMenuRadioGroup value={activeConversation.id} onValueChange={switchConversation}>
          {conversations.map((conversation) => (
            <DropdownMenuRadioItem key={conversation.id} value={conversation.id} className={ITEM_CLASS}>
              <span className="truncate">{conversation.title}</span>
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          variant="destructive"
          className={ITEM_CLASS}
          onSelect={() => deleteConversation(activeConversation.id)}
        >
          <Trash2 aria-hidden="true" />
          Xóa hội thoại đang mở
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
