import type {
  ApplyChatPlanResult,
  ChatTurnResponse,
  InitialChatTarget,
} from "@/lib/api/chat/dto";

export interface ChatEntry {
  id: string;
  role: "user" | "assistant";
  text: string;
  result?: NonNullable<ChatTurnResponse["result"]>;
  sources?: ChatTurnResponse["sources"];
  error?: boolean;
  restoringPlanId?: string;
  applied?: ApplyChatPlanResult;
}

export interface ChatContextTarget extends InitialChatTarget {
  label: string;
}
