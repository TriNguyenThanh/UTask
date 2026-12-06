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
  sources?: NonNullable<ChatTurnResponse["sources"]>;
  error?: boolean;
  restoringPlanId?: string;
  applied?: ApplyChatPlanResult;
}

export interface ChatContextTarget extends InitialChatTarget {
  label: string;
}

export interface ChatEntityLabels {
  states: Readonly<Record<string, string>>;
  sprints: Readonly<Record<string, string>>;
  tasks: Readonly<Record<string, string>>;
  members: Readonly<Record<string, string>>;
}

export const EMPTY_CHAT_ENTITY_LABELS: ChatEntityLabels = {
  states: {},
  sprints: {},
  tasks: {},
  members: {},
};
