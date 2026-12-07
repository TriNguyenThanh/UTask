import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useReducer, useRef, useState } from "react";

import { resetAiPageContext, useAiPageContext, type AiPageContext } from "@/features/ai-assistant/context/pageContext";
import { sendMockChatMessage } from "@/features/ai-assistant/mocks/mockChatAdapter";
import type { AiChatState, AiConversation, AiMessage } from "@/features/ai-assistant/types";
import { useAuth } from "@/features/auth/AuthProvider";

const NEW_CONVERSATION_TITLE = "Hội thoại mới";
const TITLE_MAX_LENGTH = 40;
const THINKING_ANNOUNCEMENT = "Trợ lý đang soạn câu trả lời.";
const FAILURE_TEXT = "Trợ lý chưa trả lời được câu này. Bạn có thể bấm Thử lại.";
const FAILURE_ANNOUNCEMENT = "Trợ lý chưa trả lời được câu này. Bạn có thể bấm Thử lại.";

/**
 * Phiếu của một lượt gửi (kế hoạch mục 5.5). Mỗi hội thoại chỉ có một phiếu sống; kết quả về muộn của phiếu cũ
 * không khớp `pending[conversationId]` nên bị bỏ.
 */
export interface AiRequestTicket {
  requestId: string;
  conversationId: string;
  userId: string | null;
  /** Ảnh chụp ngữ cảnh lúc gửi (đã sao chép, không giữ tham chiếu tới store). */
  context: AiPageContext;
  controller: AbortController;
}

export type AiChatAction =
  | { type: "reset"; userId: string | null; conversation: AiConversation }
  | { type: "newConversation"; conversation: AiConversation }
  | { type: "switchConversation"; id: string }
  | { type: "deleteConversation"; id: string; replacement: AiConversation }
  | {
      type: "begin";
      conversationId: string;
      requestId: string;
      /** Có khi là lượt gửi mới; không có khi thử lại (câu hỏi đã nằm sẵn trong hội thoại). */
      userMessage?: AiMessage;
      /** Tin lỗi cũ cần gỡ khi thử lại. */
      removeMessageId?: string;
    }
  | { type: "reply"; conversationId: string; requestId: string; messages: AiMessage[] }
  | { type: "fail"; conversationId: string; requestId: string; message: AiMessage };

export function createConversation(): AiConversation {
  return { id: crypto.randomUUID(), title: NEW_CONVERSATION_TITLE, messages: [], createdAt: new Date().toISOString() };
}

export function createInitialChatState(userId: string | null, conversation = createConversation()): AiChatState {
  return { userId, conversations: [conversation], activeId: conversation.id, pending: {}, announcement: "" };
}

function titleFrom(text: string) {
  const single = text.replace(/\s+/g, " ").trim();
  return single.length > TITLE_MAX_LENGTH ? `${single.slice(0, TITLE_MAX_LENGTH - 1)}…` : single;
}

function updateConversation(
  state: AiChatState,
  conversationId: string,
  update: (conversation: AiConversation) => AiConversation,
): AiConversation[] {
  return state.conversations.map((conversation) => (conversation.id === conversationId ? update(conversation) : conversation));
}

function withoutPending(pending: AiChatState["pending"], conversationId: string) {
  return Object.fromEntries(Object.entries(pending).filter(([id]) => id !== conversationId));
}

/** Reducer thuần: mọi id và thời điểm do nơi gọi truyền vào nên kết quả luôn dự đoán được. */
export function aiChatReducer(state: AiChatState, action: AiChatAction): AiChatState {
  switch (action.type) {
    case "reset":
      return createInitialChatState(action.userId, action.conversation);
    case "newConversation":
      return { ...state, conversations: [...state.conversations, action.conversation], activeId: action.conversation.id, announcement: "" };
    case "switchConversation":
      if (!state.conversations.some((conversation) => conversation.id === action.id)) return state;
      return {
        ...state,
        activeId: action.id,
        // Hội thoại được chọn vẫn đang chờ thì ô nhập bị khóa: báo lại cho trình đọc màn hình.
        announcement: state.pending[action.id] === undefined ? "" : THINKING_ANNOUNCEMENT,
      };
    case "deleteConversation": {
      if (!state.conversations.some((conversation) => conversation.id === action.id)) return state;
      const remaining = state.conversations.filter((conversation) => conversation.id !== action.id);
      const conversations = remaining.length > 0 ? remaining : [action.replacement];
      const activeId = state.activeId === action.id ? (conversations.at(-1)?.id ?? action.replacement.id) : state.activeId;
      const pending = withoutPending(state.pending, action.id);
      return {
        ...state,
        conversations,
        activeId,
        pending,
        announcement:
          state.activeId === action.id ? (pending[activeId] === undefined ? "" : THINKING_ANNOUNCEMENT) : state.announcement,
      };
    }
    case "begin": {
      const { userMessage, removeMessageId } = action;
      if (!state.conversations.some((conversation) => conversation.id === action.conversationId)) return state;
      return {
        ...state,
        conversations: updateConversation(state, action.conversationId, (conversation) => {
          const kept = removeMessageId
            ? conversation.messages.filter((message) => message.id !== removeMessageId)
            : conversation.messages;
          const isFirstQuestion = userMessage && !conversation.messages.some((message) => message.role === "user");
          return {
            ...conversation,
            title: isFirstQuestion ? titleFrom(userMessage.text) : conversation.title,
            messages: userMessage ? [...kept, userMessage] : kept,
          };
        }),
        pending: { ...state.pending, [action.conversationId]: action.requestId },
        announcement: action.conversationId === state.activeId ? THINKING_ANNOUNCEMENT : state.announcement,
      };
    }
    case "reply":
    case "fail": {
      // Phiếu đã bị thay, hội thoại đã bị xóa hoặc người dùng đã đổi: bỏ kết quả, không ghi gì.
      if (state.pending[action.conversationId] !== action.requestId) return state;
      if (!state.conversations.some((conversation) => conversation.id === action.conversationId)) return state;
      const added = action.type === "reply" ? action.messages : [action.message];
      const announcement =
        action.type === "reply" ? `Trợ lý: ${action.messages.map((message) => message.text).join(" ")}` : FAILURE_ANNOUNCEMENT;
      return {
        ...state,
        conversations: updateConversation(state, action.conversationId, (conversation) => ({
          ...conversation,
          messages: [...conversation.messages, ...added],
        })),
        pending: withoutPending(state.pending, action.conversationId),
        announcement: action.conversationId === state.activeId ? announcement : state.announcement,
      };
    }
  }
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

export interface AiChat {
  conversations: AiConversation[];
  activeConversation: AiConversation;
  /** Hội thoại đang mở có một yêu cầu chờ trả lời. */
  isBusy: boolean;
  announcement: string;
  draft: string;
  setDraft: (value: string) => void;
  context: AiPageContext;
  /** `false` khi câu hỏi rỗng hoặc hội thoại đang chờ trả lời. */
  submit: (text: string) => boolean;
  retry: (errorMessageId: string) => boolean;
  newConversation: () => void;
  switchConversation: (id: string) => void;
  deleteConversation: (id: string) => void;
}

export function useAiChat(): AiChat {
  const userId = useAuth().user?.id ?? null;
  const context = useAiPageContext();
  const [state, dispatch] = useReducer(aiChatReducer, userId, (initial) => createInitialChatState(initial));
  const stateRef = useRef(state);
  const contextRef = useRef(context);
  const userIdRef = useRef(userId);
  const tickets = useRef(new Map<string, AiRequestTicket>());
  // Bản nháp đang gõ nằm ở đây (không ở ô nhập) để đổi dạng hiển thị, vốn dựng lại khung chat, không làm mất chữ.
  const [draft, setDraft] = useState("");

  useEffect(() => {
    stateRef.current = state;
    contextRef.current = context;
    userIdRef.current = userId;
  });

  // Đổi tài khoản trong cùng phiên: hủy mọi phiếu và bỏ hội thoại của người trước trước khi vẽ lại.
  useLayoutEffect(() => {
    if (state.userId === userId) return;
    for (const ticket of tickets.current.values()) ticket.controller.abort();
    tickets.current.clear();
    resetAiPageContext();
    setDraft("");
    dispatch({ type: "reset", userId, conversation: createConversation() });
  }, [state.userId, userId]);

  useEffect(() => {
    const live = tickets.current;
    return () => {
      for (const ticket of live.values()) ticket.controller.abort();
      live.clear();
    };
  }, []);

  const start = useCallback(
    (conversationId: string, input: string, retryOf: string, options: { userMessage?: AiMessage; removeMessageId?: string; attempt: number }) => {
      // Chốt chặn của luật 3 (mục 5.5): gửi mới đè phiếu cũ của cùng hội thoại và hủy nó.
      tickets.current.get(conversationId)?.controller.abort();
      const ticket: AiRequestTicket = {
        requestId: crypto.randomUUID(),
        conversationId,
        userId: userIdRef.current,
        context: { ...contextRef.current },
        controller: new AbortController(),
      };
      tickets.current.set(conversationId, ticket);
      dispatch({
        type: "begin",
        conversationId,
        requestId: ticket.requestId,
        userMessage: options.userMessage,
        removeMessageId: options.removeMessageId,
      });

      // Phiếu còn sống khi chưa bị thay/hủy và vẫn đúng người dùng đã gửi.
      const isLive = () => tickets.current.get(conversationId) === ticket && userIdRef.current === ticket.userId;

      void (async () => {
        try {
          const messages = await sendMockChatMessage(input, ticket.context, { signal: ticket.controller.signal, attempt: options.attempt });
          if (!isLive()) return;
          dispatch({ type: "reply", conversationId, requestId: ticket.requestId, messages });
        } catch (error) {
          if (isAbortError(error) || !isLive()) return;
          const failure: AiMessage = {
            id: crypto.randomUUID(),
            role: "assistant",
            kind: "error",
            text: FAILURE_TEXT,
            retryOf,
            at: new Date().toISOString(),
          };
          dispatch({ type: "fail", conversationId, requestId: ticket.requestId, message: failure });
        } finally {
          if (tickets.current.get(conversationId) === ticket) tickets.current.delete(conversationId);
        }
      })();
    },
    [],
  );

  const submit = useCallback(
    (text: string) => {
      const trimmed = text.trim();
      const conversationId = stateRef.current.activeId;
      if (!trimmed || tickets.current.has(conversationId)) return false;
      const userMessage: AiMessage = {
        id: crypto.randomUUID(),
        role: "user",
        kind: "text",
        text: trimmed,
        at: new Date().toISOString(),
      };
      start(conversationId, trimmed, userMessage.id, { userMessage, attempt: 0 });
      return true;
    },
    [start],
  );

  const retry = useCallback(
    (errorMessageId: string) => {
      const { activeId, conversations } = stateRef.current;
      if (tickets.current.has(activeId)) return false;
      const messages = conversations.find((conversation) => conversation.id === activeId)?.messages ?? [];
      const failure = messages.find((message) => message.id === errorMessageId);
      if (failure?.kind !== "error") return false;
      const question = messages.find((message) => message.id === failure.retryOf);
      if (question?.role !== "user") return false;
      start(activeId, question.text, question.id, { removeMessageId: failure.id, attempt: 1 });
      return true;
    },
    [start],
  );

  const newConversation = useCallback(() => dispatch({ type: "newConversation", conversation: createConversation() }), []);
  const switchConversation = useCallback((id: string) => dispatch({ type: "switchConversation", id }), []);
  const deleteConversation = useCallback((id: string) => {
    tickets.current.get(id)?.controller.abort();
    tickets.current.delete(id);
    dispatch({ type: "deleteConversation", id, replacement: createConversation() });
  }, []);

  const activeConversation = state.conversations.find((conversation) => conversation.id === state.activeId) ?? state.conversations[0];

  return {
    conversations: state.conversations,
    activeConversation,
    isBusy: state.pending[state.activeId] !== undefined,
    announcement: state.announcement,
    draft,
    setDraft,
    context,
    submit,
    retry,
    newConversation,
    switchConversation,
    deleteConversation,
  };
}

export const AiChatContext = createContext<AiChat | null>(null);

export function useAiChatContext(): AiChat {
  const value = useContext(AiChatContext);
  if (!value) throw new Error("useAiChatContext must be used inside AiAssistantMount");
  return value;
}
