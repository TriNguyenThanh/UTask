import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useReducer, useRef, useState } from "react";

import { resetAiPageContext, useAiPageContext, type AiPageContext } from "@/features/ai-assistant/context/pageContext";
import { resetCourseDirectory } from "@/features/ai-assistant/data/courseDirectory";
import { resetProjectDirectory } from "@/features/ai-assistant/data/projectDirectory";
import type { AiNavigation } from "@/features/ai-assistant/hooks/useAiNavigation";
import {
  announcementOf,
  assistantText,
  choiceMessage,
  foundMessage,
  navigationCard,
  navigationFailure,
  openingMessage,
  systemStatus,
} from "@/features/ai-assistant/lib/chatMessages";
import type { DestinationFailure } from "@/features/ai-assistant/navigation/destinationFailure";
import { sendMockChatMessage, type MockChatReply } from "@/features/ai-assistant/mocks/mockChatAdapter";
import { describeStaleContext, isSameContext, type ReadyResolution, type Resolution } from "@/features/ai-assistant/navigation/resolver";
import type { AiChatState, AiConversation, AiMessage, NavigationIntent } from "@/features/ai-assistant/types";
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
  | { type: "fail"; conversationId: string; requestId: string; message: AiMessage }
  | { type: "append"; messages: AiMessage[] }
  | { type: "markRetried"; messageId: string };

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
        action.type === "reply" ? `Trợ lý: ${action.messages.map(announcementOf).join(" ")}` : FAILURE_ANNOUNCEMENT;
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
    case "append": {
      // Tin ghi thẳng vào hội thoại đang mở (kết quả bấm thẻ/lựa chọn): không qua phiếu vì không có yêu cầu bất đồng bộ.
      return {
        ...state,
        conversations: updateConversation(state, state.activeId, (conversation) => ({
          ...conversation,
          messages: [...conversation.messages, ...action.messages],
        })),
        announcement: action.messages.every((message) => message.role === "system")
          ? action.messages.map(announcementOf).join(" ")
          : `Trợ lý: ${action.messages.map(announcementOf).join(" ")}`,
      };
    }
    case "markRetried":
      return {
        ...state,
        conversations: state.conversations.map((conversation) => ({
          ...conversation,
          messages: conversation.messages.map((message) =>
            message.id === action.messageId && message.kind === "navigationFailure" ? { ...message, canRetry: false } : message,
          ),
        })),
      };
  }
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

/** Quyết định tin ghi vào hội thoại và có tự mở trang hay không, vào đúng lúc kết quả về (kế hoạch mục 5.5, luật 5). */
export function settleReply(
  reply: MockChatReply,
  ticket: AiRequestTicket,
  view: { isChatOpen: boolean; activeId: string; context: AiPageContext },
): { messages: AiMessage[]; open?: ReadyResolution } {
  if (reply.kind === "messages") return { messages: reply.messages };
  const { target, intent } = reply;
  // Chat đã đóng hoặc người dùng đang xem hội thoại khác: không ai ngờ trang tự đổi, chỉ để lại thẻ.
  if (!view.isChatOpen || ticket.conversationId !== view.activeId) {
    return { messages: [navigationCard(foundMessage(target), target, intent)] };
  }
  if (!isSameContext(ticket.context, view.context)) {
    return { messages: [navigationCard(describeStaleContext(target, view.context), target, intent)] };
  }
  return { messages: [assistantText(openingMessage(target))], open: target };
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
  /**
   * Bấm thẻ "Đi đến" hoặc một lựa chọn: giải lại quyền với ngữ cảnh hiện tại (kế hoạch mục 5.6). `ready` thì mở trang; khác
   * `ready` thì không điều hướng và hội thoại nhận câu giải thích. Trả kết quả để thẻ tự vô hiệu khi bị từ chối.
   */
  activate: (intent: NavigationIntent) => Resolution;
  /** Dòng trạng thái của hệ thống vào hội thoại đang mở; dùng cho kết quả sau khi trang đã đổi. */
  notify: (text: string) => void;
  /** Trang đích không tải được (xem `useReportDestinationFailure`): thêm tin lỗi có nút "Thử lại" và nút quay về danh sách. */
  reportNavigationFailure: (failure: DestinationFailure, intent: NavigationIntent, retried: boolean) => string;
  /** Bấm "Thử lại" trên tin lỗi điều hướng (chỉ một lần cho mỗi tin). */
  retryNavigation: (messageId: string) => void;
}

/** Phần của `useAiNavigation` mà hội thoại cần: giải ý định, điều hướng, tải lại trang lỗi và biết khung chat có đang mở. */
export type AiChatNavigation = Pick<AiNavigation, "resolve" | "go" | "isOpen" | "retryFailedPage">;

export function useAiChat(navigation: AiChatNavigation): AiChat {
  const userId = useAuth().user?.id ?? null;
  const context = useAiPageContext();
  const [state, dispatch] = useReducer(aiChatReducer, userId, (initial) => createInitialChatState(initial));
  const stateRef = useRef(state);
  const contextRef = useRef(context);
  const userIdRef = useRef(userId);
  const tickets = useRef(new Map<string, AiRequestTicket>());
  const navigationRef = useRef(navigation);
  // Bản nháp đang gõ nằm ở đây (không ở ô nhập) để đổi dạng hiển thị, vốn dựng lại khung chat, không làm mất chữ.
  const [draft, setDraft] = useState("");

  useEffect(() => {
    stateRef.current = state;
    contextRef.current = context;
    userIdRef.current = userId;
    navigationRef.current = navigation;
  });

  // Đổi tài khoản trong cùng phiên: hủy mọi phiếu và bỏ hội thoại của người trước trước khi vẽ lại.
  useLayoutEffect(() => {
    if (state.userId === userId) return;
    for (const ticket of tickets.current.values()) ticket.controller.abort();
    tickets.current.clear();
    resetAiPageContext();
    resetProjectDirectory();
    resetCourseDirectory();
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
          const reply = await sendMockChatMessage(input, ticket.context, {
            signal: ticket.controller.signal,
            attempt: options.attempt,
            // Giải SAU độ trễ của adapter (thấy danh sách vừa tải xong) nhưng với ngữ cảnh lúc gửi.
            resolve: (intent) => navigationRef.current.resolve(intent, ticket.context),
          });
          if (!isLive()) return;
          const { messages, open } = settleReply(reply, ticket, {
            isChatOpen: navigationRef.current.isOpen(),
            activeId: stateRef.current.activeId,
            context: contextRef.current,
          });
          dispatch({ type: "reply", conversationId, requestId: ticket.requestId, messages });
          if (open) void navigationRef.current.go(open);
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

  const activate = useCallback((intent: NavigationIntent): Resolution => {
    const { resolve, go } = navigationRef.current;
    const result = resolve(intent);
    if (result.status === "ready") {
      dispatch({ type: "append", messages: [assistantText(openingMessage(result))] });
      void go(result);
    } else {
      dispatch({
        type: "append",
        messages: [result.status === "needs_selection" ? choiceMessage(result.message, result.options) : assistantText(result.message)],
      });
    }
    return result;
  }, []);

  /** Ghi một dòng trạng thái của hệ thống (không phải lời trợ lý) vào hội thoại đang mở, ví dụ kết quả của lần điều hướng sâu. */
  const notify = useCallback((text: string) => dispatch({ type: "append", messages: [systemStatus(text)] }), []);

  /** Trang đích của lần điều hướng vừa rồi không tải được: báo vào hội thoại đang mở, kèm "Thử lại" (một lần) và nút quay về danh sách. */
  const reportNavigationFailure = useCallback((failure: DestinationFailure, intent: NavigationIntent, retried: boolean) => {
    const message = navigationFailure(failure, intent, retried);
    dispatch({ type: "append", messages: [message] });
    return announcementOf(message);
  }, []);

  /** "Thử lại" sau khi trang đích lỗi: tải lại trang lỗi nếu người dùng vẫn ở đó, không thì giải lại quyền rồi mở lại; chỉ dùng được một lần. */
  const retryNavigation = useCallback((messageId: string) => {
    const { activeId, conversations } = stateRef.current;
    const messages = conversations.find((conversation) => conversation.id === activeId)?.messages ?? [];
    const failure = messages.find((message) => message.id === messageId);
    if (failure?.kind !== "navigationFailure" || !failure.canRetry) return;
    dispatch({ type: "markRetried", messageId });
    const { resolve, go, retryFailedPage } = navigationRef.current;
    if (retryFailedPage(failure.pathname, failure.intent)) return;
    const result = resolve(failure.intent);
    if (result.status === "ready") {
      dispatch({ type: "append", messages: [assistantText(openingMessage(result))] });
      void go(result, { retried: true });
    } else {
      dispatch({
        type: "append",
        messages: [result.status === "needs_selection" ? choiceMessage(result.message, result.options) : assistantText(result.message)],
      });
    }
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
    activate,
    notify,
    reportNavigationFailure,
    retryNavigation,
  };
}

export const AiChatContext = createContext<AiChat | null>(null);

export function useAiChatContext(): AiChat {
  const value = useContext(AiChatContext);
  if (!value) throw new Error("useAiChatContext must be used inside AiAssistantMount");
  return value;
}
