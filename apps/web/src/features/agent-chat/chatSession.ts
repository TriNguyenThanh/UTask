import { z } from "zod";

import type { ApiClient } from "@/lib/api/client";
import { ApiError, parseApiErrorMetadata } from "@/lib/api/errors";
import type {
  ApplyChatPlanResult,
  ChatAction,
  ChatHistoryMessage,
  ChatTurnResponse,
  PublicChatPlan,
} from "@/lib/api/chat/dto";
import {
  applyChatPlan,
  cancelChatTurn,
  createChatTurn,
  getChatPlan,
  getChatPlanReceipt,
  getChatTurn,
  reviseChatPlan,
  watchChatTurn,
} from "@/lib/api/chat/endpoints";

import {
  clearChat,
  clearOtherChats,
  readChat,
  storedEntries,
  writeChat,
  type PendingPlanApply,
  type PendingSubmission,
  type RetrySubmission,
} from "./sessionStorage";
import type { ChatContextTarget, ChatEntry } from "./types";

export const CHAT_HTTP_TIMEOUT_MS = 15000;
export const CHAT_STREAM_WINDOW_MS = 30000;
export const CHAT_MAX_MESSAGE_CHARACTERS = 64000;
export const CHAT_MAX_HISTORY_MESSAGES = 100;
export const CHAT_MAX_HISTORY_CHARACTERS = 200000;
export const CHAT_MAX_ENTRIES = 200;

export interface ChatState {
  sessionId: string;
  open: boolean;
  draft: string;
  entries: readonly ChatEntry[];
  target: ChatContextTarget | null;
  activeTurnId: string | null;
  turnStatus: ChatTurnResponse["status"] | null;
  sending: boolean;
  cancelling: boolean;
  busyPlanId: string | null;
  notice: string | null;
  retryable: boolean;
  retryKind: "submission" | "turn" | null;
  retryAt: number | null;
  historyTrimmed: boolean;
  storageAvailable: boolean;
}

export function chatHistory(entries: readonly ChatEntry[]) {
  const all = entries
    .filter((entry) => !entry.error && entry.text.trim())
    .map(
      ({ role, text }) =>
        ({ role, content: text }) satisfies ChatHistoryMessage,
    );
  const history: ChatHistoryMessage[] = [];
  let characters = 0;
  for (const message of all.slice().reverse()) {
    const count = Array.from(message.content).length;
    if (
      history.length >= CHAT_MAX_HISTORY_MESSAGES ||
      characters + count > CHAT_MAX_HISTORY_CHARACTERS
    )
      break;
    history.unshift(message);
    characters += count;
  }
  return { history, trimmed: history.length < all.length };
}

export function safeServerMessage(raw: unknown): string | null {
  const message = typeof raw === "string" ? raw.trim() : "";
  return message &&
    message.length <= 400 &&
    !/\b(traceback|exception|select\s+.*from)\b|error:\s|https?:\/\/|^\s*at\s+/im.test(
      message,
    )
    ? message
    : null;
}

/** A user-facing error normalized by the chat session. */
export class ChatSessionError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ChatSessionError";
  }
}

const budgetExceededMessage =
  "Yêu cầu này vượt giới hạn xử lý của một lượt. Vui lòng thu gọn phạm vi hoặc chia thành các yêu cầu nhỏ hơn.";
const rateLimitedMessage =
  "Bạn đang gửi yêu cầu quá nhanh. Hãy chờ một chút rồi thử lại.";

const contextErrorMessages: Record<string, string> = {
  AUTH_UNAVAILABLE:
    "Chưa thể kiểm tra phiên đăng nhập lúc này. Vui lòng thử lại sau.",
  CONTEXT_UNAVAILABLE:
    "Chưa lấy được dữ liệu dự án để xử lý yêu cầu. Vui lòng thử lại sau.",
  CONTEXT_INVALID:
    "Dữ liệu dự án nhận được chưa hợp lệ để xử lý yêu cầu. Vui lòng thử lại sau.",
  CONTEXT_STALE:
    "Đề xuất hoặc dữ liệu dự án đã thay đổi. Hãy tải lại trước khi chỉnh sửa.",
};

function publicErrorCode(
  code: string | null | undefined,
  reason: string | null | undefined,
) {
  if (
    reason &&
    (Object.hasOwn(contextErrorMessages, reason) ||
      reason === "BUDGET_EXCEEDED" ||
      reason === "RATE_LIMITED")
  )
    return reason;
  if (reason === "REQUEST_RATE_LIMIT" || reason === "ACTIVE_REQUEST_LIMIT")
    return "RATE_LIMITED";
  return code ?? "";
}

function mayRepeatInput(
  code: string | null | undefined,
  reason: string | null | undefined,
) {
  return ![code, reason].some(
    (value) => value === "BUDGET_EXCEEDED" || value === "CONTEXT_TOO_LARGE",
  );
}

function friendlyError(error: unknown) {
  if (error instanceof ApiError) {
    const code = publicErrorCode(error.code, error.reason);
    const message = safeServerMessage(error.message);
    if (error.status === 401 || code === "AUTHENTICATION_REQUIRED")
      return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục.";
    if (
      error.status === 403 ||
      error.status === 404 ||
      [
        "TARGET_ACCESS_DENIED",
        "CHAT_TURN_NOT_FOUND",
        "PLAN_NOT_FOUND",
      ].includes(code)
    )
      return "Không thể tiếp tục cuộc trò chuyện này. Hãy kiểm tra quyền truy cập và mở lại dự án.";
    if (Object.hasOwn(contextErrorMessages, code))
      return message ?? contextErrorMessages[code];
    if (code === "CHAT_TURN_ACTIVE")
      return (
        message ??
        "Cuộc trò chuyện đang có lượt xử lý. Hãy chờ lượt hiện tại hoàn tất."
      );
    if (code === "CHAT_SESSION_CONFLICT")
      return (
        message ??
        "Phiên trò chuyện không khớp với yêu cầu này. Hãy mở phiên mới."
      );
    if (code === "IDEMPOTENCY_CONFLICT")
      return (
        message ??
        "Yêu cầu gửi lại không khớp với nội dung trước đó. Hãy gửi yêu cầu mới."
      );
    if (["VERSION_CONFLICT", "PLAN_MISMATCH"].includes(code))
      return (
        message ??
        "Đề xuất hoặc dữ liệu dự án đã thay đổi. Hãy tải lại trước khi chỉnh sửa."
      );
    if (
      error.status === 410 ||
      ["PLAN_EXPIRED", "CHAT_INPUT_EXPIRED"].includes(code)
    )
      return (
        message ??
        "Lượt trò chuyện hoặc đề xuất đã hết hạn. Hãy gửi yêu cầu mới."
      );
    if (code === "BUDGET_EXCEEDED") return message ?? budgetExceededMessage;
    if (error.status === 429 || code === "RATE_LIMITED")
      return message ?? rateLimitedMessage;
    if (
      error.status === 422 ||
      error.status === 400 ||
      ["INVALID_INPUT", "PLAN_INVALID", "CONTEXT_TOO_LARGE"].includes(code)
    )
      return (
        message ??
        "Chưa gửi được nội dung này. Hãy kiểm tra và điều chỉnh yêu cầu."
      );
    if ((error.status >= 500 || error.code !== null) && message) return message;
  }
  return "Chưa thể hoàn thành yêu cầu. Hãy kiểm tra kết nối rồi thử lại.";
}

function friendlyApplyError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục.";
    }
    if (error.code === "PLAN_EXPIRED" || error.status === 410) {
      return "Kế hoạch đã hết hạn. Hãy tải lại hoặc yêu cầu đề xuất mới.";
    }
    if (error.code === "VERSION_CONFLICT" || error.code === "CONTEXT_STALE") {
      return "Dữ liệu dự án đã thay đổi so với lúc lập kế hoạch. Hãy làm mới và tạo lại đề xuất.";
    }
    if (error.code === "PLAN_MISMATCH") {
      return "Thông tin hoặc phiên bản kế hoạch không khớp với bản đã xác nhận.";
    }
    if (error.code === "PLAN_NOT_FOUND") {
      return "Không tìm thấy kế hoạch này để xác minh.";
    }
    if (error.code === "AI_OPERATION_CONFLICT") {
      return "Kế hoạch này đã được áp dụng trước đó.";
    }
    if (error.code === "TEACHER_MUTATION_RESTRICTED") {
      return "Giảng viên không thể trực tiếp áp dụng thay đổi vào dự án.";
    }
    if (
      error.code === "LEADER_PERMISSION_REQUIRED" ||
      error.code === "PERMISSION_DENIED" ||
      error.status === 403
    ) {
      return "Bạn không có quyền áp dụng kế hoạch hoặc thao tác này trên dự án.";
    }
    if (error.code === "BUDGET_EXCEEDED") {
      return safeServerMessage(error.message) ?? budgetExceededMessage;
    }
    if (error.code === "RATE_LIMITED" || error.status === 429) {
      return safeServerMessage(error.message) ?? rateLimitedMessage;
    }
    if (error.code && Object.hasOwn(contextErrorMessages, error.code)) {
      return (
        safeServerMessage(error.message) ?? contextErrorMessages[error.code]
      );
    }
    if (error.code === "AI_DEPENDENCY_UNAVAILABLE" || error.status === 503) {
      return "Dịch vụ xác minh AI hiện chưa sẵn sàng. Bạn có thể thử lại sau.";
    }
    if (error.status === 0) {
      return "Chưa thể kết nối để áp dụng kế hoạch. Bạn có thể bấm Áp dụng lại.";
    }
    if ([400, 409, 422].includes(error.status)) {
      const message = safeServerMessage(error.message);
      if (message) return message;
    }
  }
  return "Chưa áp dụng được kế hoạch. Hãy kiểm tra lại dữ liệu dự án rồi thử lại.";
}

function friendlyTurnError(turn: ChatTurnResponse) {
  if (turn.status === "cancelled") {
    return "Đã hủy lượt trả lời.";
  }
  if (turn.status === "expired") {
    return "Lượt trả lời đã hết hạn. Bạn có thể gửi yêu cầu mới.";
  }
  const message = safeServerMessage(turn.error?.message);
  if (message) {
    return message;
  }
  const code = publicErrorCode(
    turn.error?.code,
    parseApiErrorMetadata(turn.error).reason,
  );
  if (Object.hasOwn(contextErrorMessages, code))
    return contextErrorMessages[code];
  if (code === "BUDGET_EXCEEDED") return budgetExceededMessage;
  if (code === "RATE_LIMITED") return rateLimitedMessage;
  if (code === "TARGET_ACCESS_DENIED") {
    return "Bạn không có quyền truy cập vào dự án hoặc mục tiêu này.";
  }
  if (code === "PROVIDER_UNAVAILABLE") {
    return "Dữ liệu hoặc dịch vụ phân tích hiện chưa sẵn sàng. Bạn có thể thử lại sau.";
  }
  return "Chưa hoàn thành được yêu cầu. Bạn có thể diễn đạt lại và gửi tin nhắn mới.";
}

function pause(signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    const done = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", done);
      resolve();
    };
    const timer = setTimeout(done, 1000);
    signal.addEventListener("abort", done, { once: true });
  });
}

/** Per authenticated user/Project; transcript never enters the query cache or localStorage. */
export interface ChatSessionCallbacks {
  onPlanApplied?: (receipt: ApplyChatPlanResult) => void;
  onWorkspaceStale?: () => void;
}

export class ChatSession {
  private state: ChatState;
  private readonly listeners = new Set<() => void>();
  private controller: AbortController | null = null;
  private planController: AbortController | null = null;
  private pending: PendingSubmission | null;
  private retrySubmission: RetrySubmission | null;
  private pendingApply: PendingPlanApply | null;
  private restoredPlanIds: { entryId: string; planId: string }[];
  private alive = false;
  private generation = 0;
  private callbacks: ChatSessionCallbacks = {};

  constructor(
    private client: ApiClient,
    readonly userId: string,
    readonly projectId: string,
    callbacks: ChatSessionCallbacks = {},
  ) {
    this.callbacks = callbacks;
    const saved = readChat(userId, projectId);
    this.pending = saved?.pending ?? null;
    this.retrySubmission = saved?.retrySubmission ?? null;
    this.pendingApply = saved?.pendingApply ?? null;
    this.restoredPlanIds = (saved?.entries ?? []).flatMap((entry) =>
      entry.planId ? [{ entryId: entry.id, planId: entry.planId }] : [],
    );
    this.state = {
      sessionId: saved?.sessionId ?? crypto.randomUUID(),
      open: saved?.open ?? false,
      draft: saved?.draft ?? "",
      entries: (saved?.entries ?? []).map(
        ({ planId, questions, visualizations, ...entry }) => ({
          ...entry,
          ...(planId ? { restoringPlanId: planId } : {}),
          ...(visualizations?.length && !entry.error
            ? {
                result: {
                  kind: "answer" as const,
                  message: entry.text,
                  visualizations,
                },
              }
            : {}),
          ...(questions
            ? {
                result: {
                  kind: "clarification" as const,
                  message: entry.text,
                  questions,
                },
              }
            : {}),
        }),
      ),
      target: saved?.target ?? null,
      activeTurnId: saved?.activeTurnId ?? null,
      turnStatus: saved?.activeTurnId ? "running" : null,
      sending: false,
      cancelling: false,
      busyPlanId: null,
      notice: this.pending
        ? "Tin nhắn trước chưa nhận được kết quả. Bấm Thử lại để kiểm tra cùng yêu cầu."
        : this.retrySubmission?.available
          ? "Bạn có thể bấm Thử lại để gửi lại yêu cầu trước."
          : null,
      retryable: Boolean(
        this.pending || saved?.activeTurnId || this.retrySubmission?.available,
      ),
      retryKind: this.pending
        ? "submission"
        : saved?.activeTurnId || this.retrySubmission?.available
          ? "turn"
          : null,
      retryAt: this.retrySubmission?.retryAt ?? null,
      historyTrimmed: false,
      storageAvailable: true,
    };
  }

  getSnapshot = () => this.state;
  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };
  setClient(client: ApiClient) {
    this.client = client;
  }

  setCallbacks(callbacks: ChatSessionCallbacks) {
    this.callbacks = callbacks;
  }

  private update(patch: Partial<ChatState>) {
    if (!this.alive) return;
    this.state = { ...this.state, ...patch };
    if (this.retrySubmission && patch.retryAt !== undefined)
      this.retrySubmission = {
        ...this.retrySubmission,
        retryAt: patch.retryAt,
      };
    if (
      this.retrySubmission &&
      !this.state.entries.some(
        (entry) => entry.id === this.retrySubmission?.userEntryId,
      )
    ) {
      this.retrySubmission = null;
      this.state = {
        ...this.state,
        retryable: Boolean(this.pending || this.state.activeTurnId),
        retryKind: this.pending
          ? "submission"
          : this.state.activeTurnId
            ? "turn"
            : null,
        retryAt: null,
      };
    }
    const persisted = writeChat({
      version: 1,
      userId: this.userId,
      projectId: this.projectId,
      sessionId: this.state.sessionId,
      open: this.state.open,
      draft: this.state.draft,
      entries: storedEntries(this.state.entries),
      target: this.state.target,
      activeTurnId: this.state.activeTurnId,
      pending: this.pending,
      pendingApply: this.pendingApply,
      retrySubmission: this.retrySubmission,
    });
    if (!persisted && this.state.storageAvailable)
      this.state = { ...this.state, storageAvailable: false };
    this.listeners.forEach((listener) => listener());
  }

  start() {
    this.alive = true;
    clearOtherChats(this.userId, this.projectId);
    this.update({});
    const restored = this.restoredPlanIds;
    if (restored.length || this.pendingApply) {
      const controller = new AbortController();
      this.planController = controller;
      if (restored.length) void this.restorePlans(restored, controller.signal);
      if (this.pendingApply) void this.reconcilePendingApply(controller.signal);
    }
    if (this.state.activeTurnId) {
      if ((this.state.retryAt ?? 0) > Date.now()) {
        this.update({
          notice:
            "Chưa cập nhật được lượt trả lời. Bấm Thử lại để kiểm tra lại sau thời gian chờ.",
        });
      } else void this.resume();
    }
  }

  dispose() {
    this.alive = false;
    this.generation++;
    const generation = this.generation;
    // React replays effect cleanup/start synchronously; a real unmount stays inactive.
    void Promise.resolve().then(() => {
      if (!this.alive && this.generation === generation)
        this.retrySubmission = null;
    });
    this.controller?.abort();
    this.planController?.abort();
    clearChat(this.userId, this.projectId);
  }

  setOpen = (open: boolean) => this.update({ open });
  setDraft = (draft: string) => this.update({ draft });
  setTarget = (target: ChatContextTarget | null) =>
    this.update({
      target: target && z.uuid().safeParse(target.id).success ? target : null,
    });

  newSession = () => {
    this.generation++;
    this.controller?.abort();
    this.planController?.abort();
    this.pending = null;
    this.retrySubmission = null;
    this.pendingApply = null;
    this.restoredPlanIds = [];
    this.update({
      sessionId: crypto.randomUUID(),
      entries: [],
      draft: "",
      activeTurnId: null,
      turnStatus: null,
      sending: false,
      cancelling: false,
      busyPlanId: null,
      notice: null,
      retryable: false,
      retryKind: null,
      retryAt: null,
      historyTrimmed: false,
    });
  };

  private deny(error: unknown) {
    if (
      error instanceof ApiError &&
      ([401, 403, 404].includes(error.status) ||
        [
          "AUTHENTICATION_REQUIRED",
          "TARGET_ACCESS_DENIED",
          "CHAT_TURN_NOT_FOUND",
          "PLAN_NOT_FOUND",
        ].includes(error.code ?? ""))
    ) {
      this.pending = null;
      this.retrySubmission = null;
      this.pendingApply = null;
      this.generation++;
      this.controller?.abort();
      this.planController?.abort();
      this.update({
        entries: [],
        draft: "",
        activeTurnId: null,
        turnStatus: null,
        sending: false,
        cancelling: false,
        busyPlanId: null,
        notice: friendlyError(error),
        retryable: false,
        retryKind: null,
        retryAt: null,
      });
      clearChat(this.userId, this.projectId);
      return true;
    }
    return false;
  }

  send = async () => {
    if (
      this.state.sending ||
      this.state.activeTurnId ||
      this.pending ||
      this.state.busyPlanId
    )
      return;
    if (!z.uuid().safeParse(this.projectId).success) return;
    const message = this.state.draft.trim();
    if (!message || Array.from(message).length > CHAT_MAX_MESSAGE_CHARACTERS)
      return;
    const { history, trimmed } = chatHistory(this.state.entries);
    this.pending = {
      key: crypto.randomUUID(),
      input: {
        project_id: this.projectId,
        session_id: this.state.sessionId,
        message,
        history,
        ...(this.state.target
          ? {
              initial_target: {
                type: this.state.target.type,
                id: this.state.target.id,
              },
            }
          : {}),
      },
    };
    const userEntryId = crypto.randomUUID();
    this.retrySubmission = {
      userEntryId,
      input: this.pending.input,
      turnId: null,
      available: false,
      retryAt: null,
    };
    this.update({
      retryAt: null,
      retryKind: null,
      entries: [
        ...this.state.entries,
        { id: userEntryId, role: "user" as const, text: message },
      ].slice(-CHAT_MAX_ENTRIES),
      draft: "",
      historyTrimmed: trimmed,
    });
    await this.submit();
  };

  retry = async () => {
    if (
      this.state.sending ||
      !this.state.retryable ||
      (this.state.retryAt ?? 0) > Date.now()
    )
      return;
    if (this.state.activeTurnId) await this.resume();
    else if (this.pending) await this.submit();
    else if (this.retrySubmission?.available) {
      const retry = this.retrySubmission;
      this.pending = { key: crypto.randomUUID(), input: retry.input };
      this.retrySubmission = {
        ...retry,
        turnId: null,
        available: false,
        retryAt: null,
      };
      this.update({
        entries: this.state.entries.filter(
          (entry) => entry.id !== "turn-" + retry.turnId,
        ),
      });
      await this.submit();
    }
  };

  private async submit() {
    if (!this.pending) return;
    const submission = this.pending;
    const generation = this.generation;
    this.controller?.abort();
    const controller = new AbortController();
    this.controller = controller;
    this.update({
      sending: true,
      notice: null,
      retryable: false,
      retryKind: null,
      retryAt: null,
    });
    try {
      const turn = await this.request(
        (signal) =>
          createChatTurn(this.client, submission.input, submission.key, signal),
        controller.signal,
      );
      if (!this.current(generation, controller.signal)) return;
      this.checkTurn(turn);
      this.pending = null;
      this.accept(turn);
      if (!this.current(generation, controller.signal)) return;
      this.update({ sending: false });
      if (this.state.activeTurnId)
        await this.monitor(turn.turn_id, controller, generation);
    } catch (error) {
      if (!this.current(generation, controller.signal) || this.deny(error))
        return;
      const metadata = error instanceof ApiError ? error.retryable : null;
      const knownFailure =
        error instanceof ApiError &&
        (metadata !== null ||
          (error.status >= 400 &&
            (error.code !== null || error.reason !== null)) ||
          (error.status >= 400 && error.status < 500));
      const retryAt =
        error instanceof ApiError && error.retryAfterSeconds !== null
          ? Date.now() + error.retryAfterSeconds * 1000
          : null;
      if (knownFailure) {
        this.pending = null;
        this.retrySubmission =
          metadata === true &&
          mayRepeatInput(error.code, error.reason) &&
          this.retrySubmission
            ? { ...this.retrySubmission, available: true, retryAt }
            : null;
      }
      if (this.pending && this.retrySubmission)
        this.retrySubmission = { ...this.retrySubmission, retryAt };
      const retryable = Boolean(
        this.pending || this.retrySubmission?.available,
      );
      this.update({
        sending: false,
        notice: friendlyError(error),
        retryable,
        retryKind: this.pending ? "submission" : retryable ? "turn" : null,
        retryAt: retryable ? retryAt : null,
      });
    }
  }

  private current(generation: number, signal: AbortSignal) {
    return this.alive && this.generation === generation && !signal.aborted;
  }

  private checkTurn(turn: ChatTurnResponse, turnId?: string) {
    if (
      turn.project_id !== this.projectId ||
      turn.session_id !== this.state.sessionId ||
      (turnId && turn.turn_id !== turnId) ||
      (turn.result?.kind === "plan" &&
        turn.result.plan.project_id !== this.projectId)
    ) {
      throw new ApiError({
        status: 502,
        message: "Phản hồi không phù hợp với cuộc trò chuyện.",
      });
    }
  }

  private accept(turn: ChatTurnResponse) {
    if (
      turn.status === "failed" &&
      turn.error &&
      this.deny(
        new ApiError({
          status:
            typeof turn.error.status_code === "number"
              ? turn.error.status_code
              : 0,
          code: typeof turn.error.code === "string" ? turn.error.code : null,
          message:
            typeof turn.error.message === "string" ? turn.error.message : "",
        }),
      )
    )
      return;
    const running = turn.status === "queued" || turn.status === "running";
    if (this.retrySubmission)
      this.retrySubmission = { ...this.retrySubmission, turnId: turn.turn_id };
    if (running) {
      this.update({
        activeTurnId: turn.turn_id,
        turnStatus: turn.status,
        notice: null,
        retryable: false,
      });
      return;
    }
    const id = "turn-" + turn.turn_id;
    let entry: ChatEntry;
    if (turn.status === "succeeded" && turn.result) {
      entry = {
        id,
        role: "assistant",
        text: turn.result.message,
        result: turn.result,
        sources: turn.sources?.length
          ? turn.sources
          : turn.result.kind === "answer"
            ? turn.result.sources?.map((source) => ({
                ...source,
                status: "available",
              }))
            : [],
      };
    } else {
      entry = {
        id,
        role: "assistant",
        error: turn.status !== "cancelled",
        text: friendlyTurnError(turn),
      };
    }
    const metadata = parseApiErrorMetadata(turn.error);
    const retryable =
      turn.status === "failed" &&
      metadata.retryable === true &&
      mayRepeatInput(turn.error?.code, metadata.reason) &&
      Boolean(this.retrySubmission);
    const retryAt =
      retryable && metadata.retryAfterSeconds != null
        ? Date.now() + metadata.retryAfterSeconds * 1000
        : null;
    this.retrySubmission =
      retryable && this.retrySubmission
        ? { ...this.retrySubmission, available: true, retryAt }
        : null;
    this.update({
      activeTurnId: null,
      turnStatus: turn.status,
      notice: retryable
        ? "Bạn có thể bấm Thử lại để gửi lại yêu cầu trước."
        : null,
      retryable,
      retryKind: retryable ? "turn" : null,
      retryAt,
      entries: [
        ...this.state.entries.filter((item) => item.id !== id),
        entry,
      ].slice(-CHAT_MAX_ENTRIES),
    });
  }

  private async resume() {
    const id = this.state.activeTurnId;
    if (!id) return;
    this.controller?.abort();
    const controller = new AbortController();
    this.controller = controller;
    const generation = this.generation;
    this.update({
      sending: true,
      notice: null,
      retryable: false,
      retryKind: null,
      retryAt: null,
    });
    try {
      const turn = await this.request(
        (signal) => getChatTurn(this.client, id, signal),
        controller.signal,
      );
      if (!this.current(generation, controller.signal)) return;
      this.checkTurn(turn, id);
      this.accept(turn);
      if (!this.current(generation, controller.signal)) return;
      this.update({ sending: false });
      if (this.state.activeTurnId)
        await this.monitor(id, controller, generation);
    } catch (error) {
      if (this.current(generation, controller.signal) && !this.deny(error))
        this.update({
          sending: false,
          notice: friendlyError(error),
          retryable: !(error instanceof ApiError) || error.retryable !== false,
          retryKind: "turn",
          retryAt:
            error instanceof ApiError && error.retryAfterSeconds !== null
              ? Date.now() + error.retryAfterSeconds * 1000
              : null,
        });
    }
  }

  private async monitor(
    id: string,
    controller: AbortController,
    generation: number,
  ) {
    try {
      await this.request(
        (streamSignal) =>
          watchChatTurn(
            this.client,
            id,
            (turn) => {
              if (
                !this.current(generation, controller.signal) ||
                this.state.activeTurnId !== id
              )
                return;
              this.checkTurn(turn, id);
              this.accept(turn);
            },
            streamSignal,
          ),
        controller.signal,
        CHAT_STREAM_WINDOW_MS,
      );
    } catch (error) {
      if (!this.current(generation, controller.signal) || this.deny(error))
        return;
      if (
        error instanceof ApiError &&
        (error.retryable === false || error.retryAfterSeconds !== null)
      ) {
        this.update({
          notice: friendlyError(error),
          retryable: error.retryable !== false,
          retryKind: error.retryable === false ? null : "turn",
          retryAt:
            error.retryAfterSeconds !== null
              ? Date.now() + error.retryAfterSeconds * 1000
              : null,
        });
        return;
      }
      if (error instanceof ApiError && error.code !== null)
        this.update({ notice: friendlyError(error) });
      // A disconnected stream is reconciled with GET; it never creates another turn.
    }
    let failures = 0;
    while (
      this.current(generation, controller.signal) &&
      this.state.activeTurnId === id
    ) {
      await pause(controller.signal);
      if (!this.current(generation, controller.signal)) return;
      try {
        const turn = await this.request(
          (signal) => getChatTurn(this.client, id, signal),
          controller.signal,
        );
        if (!this.current(generation, controller.signal)) return;
        this.checkTurn(turn, id);
        this.accept(turn);
        failures = 0;
      } catch (error) {
        if (!this.current(generation, controller.signal) || this.deny(error))
          return;
        if (
          (error instanceof ApiError &&
            (error.retryable === false || error.retryAfterSeconds !== null)) ||
          ++failures >= 3
        ) {
          this.update({
            sending: false,
            notice: friendlyError(error),
            retryable:
              !(error instanceof ApiError) || error.retryable !== false,
            retryKind: "turn",
            retryAt:
              error instanceof ApiError && error.retryAfterSeconds !== null
                ? Date.now() + error.retryAfterSeconds * 1000
                : null,
          });
          return;
        }
      }
    }
  }

  cancel = async () => {
    const id = this.state.activeTurnId;
    if (!id || this.state.cancelling) return;
    this.controller?.abort();
    const controller = new AbortController();
    this.controller = controller;
    const generation = this.generation;
    this.update({ cancelling: true, notice: null });
    try {
      const turn = await this.request(
        (signal) => cancelChatTurn(this.client, id, signal),
        controller.signal,
      );
      if (!this.current(generation, controller.signal)) return;
      this.checkTurn(turn, id);
      this.accept(turn);
      if (!this.current(generation, controller.signal)) return;
      this.update({ cancelling: false });
      if (this.state.activeTurnId)
        void this.monitor(id, controller, generation);
    } catch (error) {
      if (this.current(generation, controller.signal) && !this.deny(error))
        this.update({
          cancelling: false,
          notice: friendlyError(error),
          retryable: !(error instanceof ApiError) || error.retryable !== false,
          retryKind: "turn",
          retryAt:
            error instanceof ApiError && error.retryAfterSeconds !== null
              ? Date.now() + error.retryAfterSeconds * 1000
              : null,
        });
    }
  };

  private async restorePlans(
    ids: { entryId: string; planId: string }[],
    signal: AbortSignal,
  ) {
    const generation = this.generation;
    for (const { entryId, planId } of ids) {
      if (!this.current(generation, signal)) return;
      try {
        const plan = await this.request(
          (requestSignal) => getChatPlan(this.client, planId, requestSignal),
          signal,
        );
        if (!this.current(generation, signal)) return;
        this.checkPlan(plan, { id: planId });
        this.replacePlan(entryId, plan);
        this.restoredPlanIds = this.restoredPlanIds.filter(
          (item) => item.entryId !== entryId,
        );
      } catch (error) {
        if (!this.current(generation, signal) || this.deny(error)) return;
        this.update({ notice: friendlyError(error) });
      }
    }
  }

  private async request<T>(
    operation: (signal: AbortSignal) => Promise<T>,
    parent: AbortSignal,
    timeout = CHAT_HTTP_TIMEOUT_MS,
  ) {
    const controller = new AbortController();
    const abort = () => controller.abort();
    if (parent.aborted) controller.abort();
    parent.addEventListener("abort", abort, { once: true });
    const timer = setTimeout(abort, timeout);
    try {
      return await operation(controller.signal);
    } finally {
      clearTimeout(timer);
      parent.removeEventListener("abort", abort);
    }
  }

  private checkPlan(
    plan: PublicChatPlan,
    expected: { id: string } | { parentId: string },
  ) {
    if (
      plan.project_id !== this.projectId ||
      ("id" in expected && plan.plan_id !== expected.id) ||
      ("parentId" in expected && plan.parent_plan_id !== expected.parentId)
    ) {
      throw new ApiError({
        status: 502,
        message: "Phản hồi không phù hợp với đề xuất đã chọn.",
      });
    }
  }

  private replacePlan(entryId: string, plan: PublicChatPlan) {
    if (plan.project_id !== this.projectId)
      throw new ApiError({
        status: 502,
        message: "Đề xuất không thuộc dự án hiện tại.",
      });
    this.update({
      entries: this.state.entries.map((entry) =>
        entry.id === entryId
          ? { ...entry, result: { kind: "plan", message: entry.text, plan } }
          : entry,
      ),
    });
  }

  revise = async (
    entryId: string,
    plan: PublicChatPlan,
    actions: ChatAction[],
  ) => {
    await this.planRequest(
      entryId,
      plan,
      (signal) => reviseChatPlan(this.client, plan.plan_id, actions, signal),
      { parentId: plan.plan_id },
    );
  };
  reload = async (entryId: string, plan: PublicChatPlan) => {
    await this.planRequest(
      entryId,
      plan,
      (signal) => getChatPlan(this.client, plan.plan_id, signal),
      { id: plan.plan_id },
    );
  };

  apply = async (
    entryId: string,
    plan: PublicChatPlan,
  ): Promise<ApplyChatPlanResult> => {
    if (
      this.state.busyPlanId ||
      this.state.activeTurnId ||
      this.state.sending
    ) {
      throw new ChatSessionError("Đang có thao tác khác đang xử lý.");
    }
    const matchingPending =
      this.pendingApply &&
      this.pendingApply.planId === plan.plan_id &&
      this.pendingApply.version === plan.version &&
      this.pendingApply.digest === plan.digest
        ? this.pendingApply
        : null;
    if (!matchingPending && Date.parse(plan.expires_at) <= Date.now()) {
      throw new ChatSessionError(
        "Kế hoạch đã hết hạn. Hãy tải lại hoặc yêu cầu đề xuất mới.",
      );
    }
    const idempotencyKey =
      matchingPending?.idempotencyKey ?? crypto.randomUUID();
    this.pendingApply = {
      entryId,
      planId: plan.plan_id,
      version: plan.version,
      digest: plan.digest,
      idempotencyKey,
    };
    const controller = new AbortController();
    this.planController = controller;
    const generation = this.generation;
    this.update({ busyPlanId: plan.plan_id, notice: null });
    try {
      const receipt = await this.request(
        (signal) =>
          applyChatPlan(
            this.client,
            this.projectId,
            {
              plan_id: plan.plan_id,
              version: plan.version,
              digest: plan.digest,
            },
            idempotencyKey,
            signal,
          ),
        controller.signal,
      );
      if (!this.current(generation, controller.signal)) {
        throw new DOMException("Aborted", "AbortError");
      }
      if (
        receipt.plan_id !== plan.plan_id ||
        receipt.project_id !== this.projectId
      ) {
        throw new ApiError({
          status: 502,
          message: "Biên nhận áp dụng không khớp với kế hoạch đã chọn.",
        });
      }
      this.markEntryApplied(entryId, receipt);
      return receipt;
    } catch (error) {
      if (!this.current(generation, controller.signal)) {
        throw error;
      }
      if (error instanceof ApiError && error.code === "AI_OPERATION_CONFLICT") {
        try {
          const receipt = await this.request(
            (signal) =>
              getChatPlanReceipt(
                this.client,
                this.projectId,
                plan.plan_id,
                signal,
              ),
            controller.signal,
          );
          if (this.current(generation, controller.signal)) {
            this.markEntryApplied(entryId, receipt);
            return receipt;
          }
        } catch {
          /* Fall through cleanly to conflict error message if receipt lookup fails. */
        }
      }
      if (
        error instanceof ApiError &&
        [400, 403, 404, 409, 410, 422].includes(error.status)
      ) {
        this.pendingApply = null;
        if (
          error.code === "VERSION_CONFLICT" ||
          error.code === "CONTEXT_STALE"
        ) {
          this.callbacks.onWorkspaceStale?.();
        }
      }
      if (error instanceof ApiError && error.status === 401) {
        this.deny(error);
      } else {
        this.update({ busyPlanId: null });
      }
      throw new ChatSessionError(friendlyApplyError(error));
    }
  };

  private markEntryApplied(entryId: string, receipt: ApplyChatPlanResult) {
    this.pendingApply = null;
    this.update({
      busyPlanId: null,
      entries: this.state.entries.map((entry) =>
        entry.id === entryId ||
        (entry.result?.kind === "plan" &&
          entry.result.plan.plan_id === receipt.plan_id)
          ? { ...entry, applied: receipt }
          : entry,
      ),
    });
    this.callbacks.onPlanApplied?.(receipt);
  }

  private async reconcilePendingApply(signal: AbortSignal) {
    const pending = this.pendingApply;
    if (!pending) return;
    const generation = this.generation;
    const entry = this.state.entries.find(
      (item) =>
        item.id === pending.entryId ||
        (item.result?.kind === "plan" &&
          item.result.plan.plan_id === pending.planId),
    );
    if (!entry) {
      this.pendingApply = null;
      this.update({});
      return;
    }
    if (entry.applied) {
      this.pendingApply = null;
      this.update({});
      return;
    }
    try {
      const receipt = await this.request(
        (requestSignal) =>
          getChatPlanReceipt(
            this.client,
            this.projectId,
            pending.planId,
            requestSignal,
          ),
        signal,
      );
      if (!this.current(generation, signal)) return;
      this.markEntryApplied(entry.id, receipt);
    } catch (error) {
      if (!this.current(generation, signal)) return;
      if (error instanceof ApiError && error.status === 401) {
        this.deny(error);
      }
    }
  }

  private async planRequest(
    entryId: string,
    plan: PublicChatPlan,
    request: (signal: AbortSignal) => Promise<PublicChatPlan>,
    expected: { id: string } | { parentId: string },
  ) {
    if (this.state.busyPlanId || this.state.activeTurnId || this.state.sending)
      return;
    if (Date.parse(plan.expires_at) <= Date.now()) {
      const error = new ApiError({
        status: 410,
        message: "Đề xuất đã hết hạn.",
      });
      this.update({ notice: friendlyError(error) });
      throw new ChatSessionError(friendlyError(error));
    }
    const controller = new AbortController();
    this.planController = controller;
    const generation = this.generation;
    this.update({ busyPlanId: plan.plan_id, notice: null });
    try {
      const revised = await this.request(request, controller.signal);
      if (!this.current(generation, controller.signal)) return;
      this.checkPlan(revised, expected);
      this.replacePlan(entryId, revised);
      this.update({ busyPlanId: null });
    } catch (error) {
      if (!this.current(generation, controller.signal)) return;
      if (!this.deny(error))
        this.update({ busyPlanId: null, notice: friendlyError(error) });
      throw new ChatSessionError(friendlyError(error));
    }
  }
}
