import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApiClient } from "@/lib/api/client";
import type { ChatTurnResponse, PublicChatPlan } from "@/lib/api/chat/dto";
import { ApiError } from "@/lib/api/errors";
import * as transport from "@/lib/api/chat/endpoints";

import {
  CHAT_HTTP_TIMEOUT_MS,
  CHAT_STREAM_WINDOW_MS,
  ChatSession,
  ChatSessionError,
  chatHistory,
  safeServerMessage,
} from "./chatSession";
import { readChat, writeChat, type SavedChat } from "./sessionStorage";
import type { ChatEntry } from "./types";

vi.mock("@/lib/api/chat/endpoints", () => ({
  createChatTurn: vi.fn(),
  getChatTurn: vi.fn(),
  cancelChatTurn: vi.fn(),
  getChatPlan: vi.fn(),
  reviseChatPlan: vi.fn(),
  applyChatPlan: vi.fn(),
  getChatPlanReceipt: vi.fn(),
  watchChatTurn: vi.fn(),
}));
const create = vi.mocked(transport.createChatTurn);
const get = vi.mocked(transport.getChatTurn);
const cancel = vi.mocked(transport.cancelChatTurn);
const getPlan = vi.mocked(transport.getChatPlan);
const revise = vi.mocked(transport.reviseChatPlan);
const applyPlan = vi.mocked(transport.applyChatPlan);
const getReceipt = vi.mocked(transport.getChatPlanReceipt);
const watch = vi.mocked(transport.watchChatTurn);
const userId = "user-1";
const projectId = "00000000-0000-4000-8000-000000000001";
const sessionId = "00000000-0000-4000-8000-000000000002";
const turnId = "00000000-0000-4000-8000-000000000003";
const planId = "00000000-0000-4000-8000-000000000004";
const otherId = "00000000-0000-4000-8000-000000000005";
const client: ApiClient = {
  request: vi.fn(),
  requestEnvelope: vi.fn(),
  stream: vi.fn(),
};
const sessions: ChatSession[] = [];

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
}
function plan(patch: Partial<PublicChatPlan> = {}): PublicChatPlan {
  return {
    plan_id: planId,
    project_id: projectId,
    version: 1,
    digest: "a".repeat(64),
    actions: [
      {
        action_id: "task1",
        type: "create_task",
        fields: { title: "Công việc" },
      },
    ],
    created_at: "2026-12-05T00:00:00Z",
    expires_at: "2099-12-05T00:00:00Z",
    ...patch,
  };
}
function turn(
  id: string,
  patch: Partial<ChatTurnResponse> = {},
): ChatTurnResponse {
  return {
    turn_id: turnId,
    project_id: projectId,
    session_id: id,
    status: "queued",
    created_at: "2026-12-05T00:00:00Z",
    updated_at: "2026-12-05T00:00:00Z",
    expires_at: "2099-12-05T00:00:00Z",
    ...patch,
  };
}
function answer(id: string, message = "Đã phân tích"): ChatTurnResponse {
  return turn(id, { status: "succeeded", result: { kind: "answer", message } });
}
function saved(patch: Partial<SavedChat> = {}): SavedChat {
  return {
    version: 1,
    userId,
    projectId,
    sessionId,
    open: true,
    draft: "",
    entries: [],
    target: null,
    activeTurnId: null,
    pending: null,
    ...patch,
  };
}
function session(user = userId, project = projectId) {
  const value = new ChatSession(client, user, project);
  sessions.push(value);
  value.start();
  return value;
}
async function flush() {
  for (let i = 0; i < 12; i++) await Promise.resolve();
}
function blockUntilAbort(signal: AbortSignal): Promise<void> {
  return new Promise((_, reject) => {
    if (signal.aborted) {
      reject(signal.reason);
      return;
    }
    signal.addEventListener("abort", () => reject(signal.reason), {
      once: true,
    });
  });
}
beforeEach(() => {
  vi.resetAllMocks();
  sessionStorage.clear();
  localStorage.clear();
  create.mockImplementation(async (_client, input) => turn(input.session_id));
  watch.mockImplementation((_client, _id, _onTurn, signal) =>
    blockUntilAbort(signal),
  );
});
afterEach(async () => {
  sessions.splice(0).forEach((value) => value.dispose());
  await flush();
  vi.useRealTimers();
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("chat history bounds", () => {
  it("keeps the latest 100 nonempty messages and excludes failed entries", () => {
    const entries: ChatEntry[] = Array.from({ length: 105 }, (_, i) => ({
      id: String(i),
      role: "user",
      text: `Tin ${i}`,
    }));
    entries.push(
      {
        id: "failed",
        role: "assistant",
        text: "Không thành công",
        error: true,
      },
      { id: "empty", role: "user", text: " " },
    );
    const result = chatHistory(entries);
    expect(result.trimmed).toBe(true);
    expect(result.history).toHaveLength(100);
    expect(result.history[0].content).toBe("Tin 5");
    expect(result.history.at(-1)?.content).toBe("Tin 104");
  });
  it("caps history at 200000 Unicode characters while retaining complete messages", () => {
    const entries: ChatEntry[] = [
      { id: "1", role: "user", text: "a".repeat(100000) },
      { id: "2", role: "assistant", text: "😀".repeat(100000) },
      { id: "3", role: "user", text: "b".repeat(100000) },
    ];
    const result = chatHistory(entries);
    expect(result.history).toHaveLength(2);
    expect(
      result.history.reduce(
        (sum, entry) => sum + Array.from(entry.content).length,
        0,
      ),
    ).toBe(200000);
    expect(result.trimmed).toBe(true);
  });
});

describe("chat request error messages", () => {
  it("trims bounded messages and rejects non-string input", () => {
    expect(safeServerMessage("  " + "a".repeat(400) + "  ")).toBe("a".repeat(400));
    expect(safeServerMessage({ message: "Thông báo" })).toBeNull();
    expect(safeServerMessage(null)).toBeNull();
  });

  it.each([
    [409, "CHAT_TURN_ACTIVE"],
    [409, "CHAT_SESSION_CONFLICT"],
    [409, "IDEMPOTENCY_CONFLICT"],
    [409, "VERSION_CONFLICT"],
    [409, "PLAN_MISMATCH"],
    [409, "CONTEXT_STALE"],
    [410, "PLAN_EXPIRED"],
    [410, "CHAT_INPUT_EXPIRED"],
    [400, "INVALID_INPUT"],
    [422, "PLAN_INVALID"],
    [422, "CONTEXT_TOO_LARGE"],
    [429, "BUDGET_EXCEEDED"],
    [429, "RATE_LIMITED"],
    [502, "PROVIDER_UNAVAILABLE"],
    [503, "CHAT_UNAVAILABLE"],
    [0, "CONTEXT_TOO_LARGE"],
  ])("preserves safe messages for %s %s", async (status, code) => {
    const message = "Dữ liệu đọc quá lớn. Hãy thu gọn phạm vi yêu cầu.";
    create.mockRejectedValue(new ApiError({ status, code, message }));
    const value = session();
    value.setDraft("Phân tích");
    await value.send();
    expect(value.getSnapshot().notice).toBe(message);
  });

  it.each([
    "", "   ", "a".repeat(401), "Traceback: private diagnostics",
    "Exception: private diagnostics", "SELECT password FROM users",
    "Error: private diagnostics", "https://private.example/test", "  at private.ts:2",
  ])("filters unsafe request messages %j", async (message) => {
    create.mockRejectedValue(new ApiError({ status: 503, code: "CHAT_UNAVAILABLE", message }));
    const value = session();
    value.setDraft("Phân tích");
    await value.send();
    expect(value.getSnapshot().notice).toBe("Chưa thể hoàn thành yêu cầu. Hãy kiểm tra kết nối rồi thử lại.");
  });

  describe.each([422, 429])("budget errors with HTTP %s", (status) => {
    it.each(["", "Traceback: private diagnostics"])(
      "explains how to reduce a send request when the message is %j",
      async (message) => {
        create.mockRejectedValue(new ApiError({ status, code: "BUDGET_EXCEEDED", message }));
        const value = session();
        value.setDraft("Phân tích");
        await value.send();
        expect(value.getSnapshot().notice).toBe(
          "Yêu cầu này vượt giới hạn xử lý của một lượt. Vui lòng thu gọn phạm vi hoặc chia thành các yêu cầu nhỏ hơn.",
        );
        expect(value.getSnapshot().retryable).toBe(false);
        expect(readChat(userId, projectId)?.pending).toBeNull();
        await value.retry();
        expect(create).toHaveBeenCalledOnce();
      },
    );

    describe.each(["revise", "reload", "apply"] as const)("%s", (kind) => {
      it.each(["", "Exception: private diagnostics"])(
        "uses the budget fallback when the message is %j",
        async (message) => {
          const value = session();
          const operation = kind === "revise" ? revise : kind === "reload" ? getPlan : applyPlan;
          operation.mockRejectedValue(new ApiError({ status, code: "BUDGET_EXCEEDED", message }));
          const request = kind === "revise"
            ? value.revise("entry", plan(), plan().actions)
            : kind === "reload" ? value.reload("entry", plan()) : value.apply("entry", plan());
          await expect(request).rejects.toThrow(
            "Yêu cầu này vượt giới hạn xử lý của một lượt. Vui lòng thu gọn phạm vi hoặc chia thành các yêu cầu nhỏ hơn.",
          );
          expect(value.getSnapshot().busyPlanId).toBeNull();
        },
      );
    });
  });

  it.each([
    ["", "Bạn đang gửi yêu cầu quá nhanh. Hãy chờ một chút rồi thử lại."],
    ["Đang có quá nhiều yêu cầu được xử lý. Hãy chờ một lượt hoàn tất rồi thử lại.",
      "Đang có quá nhiều yêu cầu được xử lý. Hãy chờ một lượt hoàn tất rồi thử lại."],
  ])("keeps admission-limit guidance separate from budget for message %j", async (message, expected) => {
    create.mockRejectedValue(new ApiError({ status: 429, code: "RATE_LIMITED", message }));
    const value = session();
    value.setDraft("Phân tích");
    await value.send();
    expect(value.getSnapshot().notice).toBe(expected);
  });

  it.each([
    ["BUDGET_EXCEEDED", "", "Yêu cầu này vượt giới hạn xử lý của một lượt. Vui lòng thu gọn phạm vi hoặc chia thành các yêu cầu nhỏ hơn."],
    ["BUDGET_EXCEEDED", "Traceback: private diagnostics", "Yêu cầu này vượt giới hạn xử lý của một lượt. Vui lòng thu gọn phạm vi hoặc chia thành các yêu cầu nhỏ hơn."],
    ["RATE_LIMITED", "", "Bạn đang gửi yêu cầu quá nhanh. Hãy chờ một chút rồi thử lại."],
    ["RATE_LIMITED", "Đang có quá nhiều yêu cầu được xử lý. Hãy chờ một lượt hoàn tất rồi thử lại.", "Đang có quá nhiều yêu cầu được xử lý. Hãy chờ một lượt hoàn tất rồi thử lại."],
  ])("distinguishes failed turn %s with message %j", async (code, message, expected) => {
    create.mockImplementationOnce(async (_client, input) => turn(input.session_id, {
      status: "failed", error: { code, message, retryable: false },
    }));
    const value = session();
    value.setDraft("Phân tích");
    await value.send();
    expect(value.getSnapshot().entries.at(-1)).toMatchObject({ error: true, text: expected });
    expect(value.getSnapshot()).toMatchObject({ retryable: false, activeTurnId: null, sending: false });
  });

  describe.each([
    ["AUTH_UNAVAILABLE", 503, "Chưa thể kiểm tra phiên đăng nhập lúc này. Vui lòng thử lại sau."],
    ["CONTEXT_UNAVAILABLE", 503, "Chưa lấy được dữ liệu dự án để xử lý yêu cầu. Vui lòng thử lại sau."],
    ["CONTEXT_INVALID", 502, "Dữ liệu dự án nhận được chưa hợp lệ để xử lý yêu cầu. Vui lòng thử lại sau."],
    ["CONTEXT_STALE", 409, "Đề xuất hoặc dữ liệu dự án đã thay đổi. Hãy tải lại trước khi chỉnh sửa."],
  ] as const)("context and authorization error %s", (code, status, expected) => {
    it.each(["", "Traceback: private diagnostics"])("uses a specific fallback for request message %j", async (message) => {
      const value = session();
      value.setDraft("Phân tích");
      create.mockRejectedValue(new ApiError({ status, code, message }));
      await value.send();
      expect(value.getSnapshot().notice).toBe(expected);
      expect(value.getSnapshot().entries).toHaveLength(1);
      expect(readChat(userId, projectId)).not.toBeNull();
    });
    it.each(["", "Exception: private diagnostics"])("uses a specific fallback for failed turn message %j", async (message) => {
      const value = session();
      create.mockImplementationOnce(async (_client, input) => turn(input.session_id, {
        status: "failed", error: { code, message, retryable: false },
      }));
      value.setDraft("Phân tích");
      await value.send();
      expect(value.getSnapshot().entries.at(-1)?.text).toBe(expected);
      expect(value.getSnapshot().retryable).toBe(false);
    });
    it.each(["revise", "reload", "apply"] as const)("normalizes %s and preserves a safe server message", async (kind) => {
      const value = session();
      const operation = kind === "revise" ? revise : kind === "reload" ? getPlan : applyPlan;
      const request = () => kind === "revise" ? value.revise("entry", plan(), plan().actions)
        : kind === "reload" ? value.reload("entry", plan()) : value.apply("entry", plan());
      operation.mockRejectedValueOnce(new ApiError({ status, code, message: "" }));
      // Applying a stale plan already has guidance specific to that operation.
      await expect(request()).rejects.toThrow(kind === "apply" && code === "CONTEXT_STALE"
        ? "Dữ liệu dự án đã thay đổi so với lúc lập kế hoạch. Hãy làm mới và tạo lại đề xuất."
        : expected);
      operation.mockRejectedValueOnce(new ApiError({ status, code, message: "Chưa đọc được dữ liệu cần thiết. Hãy thử lại sau." }));
      await expect(request()).rejects.toThrow(kind === "apply" && code === "CONTEXT_STALE"
        ? "Dữ liệu dự án đã thay đổi so với lúc lập kế hoạch. Hãy làm mới và tạo lại đề xuất."
        : "Chưa đọc được dữ liệu cần thiết. Hãy thử lại sau.");
      expect(value.getSnapshot().busyPlanId).toBeNull();
    });
  });

  it("does not display network exception text without a business code", async () => {
    create.mockRejectedValue(new ApiError({ status: 0, message: "private diagnostics" }));
    const value = session();
    value.setDraft("Phân tích");
    await value.send();
    expect(value.getSnapshot().notice).not.toContain("private diagnostics");
  });

  it.each(["revise", "reload"] as const)("normalizes %s errors and clears busy state", async (kind) => {
    const value = session();
    const message = "Dữ liệu đọc quá lớn. Hãy thu gọn phạm vi yêu cầu.";
    (kind === "revise" ? revise : getPlan).mockRejectedValue(new ApiError({ status: 422, code: "CONTEXT_TOO_LARGE", message }));
    const request = kind === "revise" ? value.revise("entry", plan(), plan().actions) : value.reload("entry", plan());
    await expect(request).rejects.toBeInstanceOf(ChatSessionError);
    await expect(request).rejects.toThrow(message);
    expect(value.getSnapshot()).toMatchObject({ notice: message, busyPlanId: null });
  });

  it("shows a coded SSE error while reconciling the same turn with GET", async () => {
    vi.useFakeTimers();
    watch.mockRejectedValue(new ApiError({ status: 0, code: "CONTEXT_TOO_LARGE", message: "Dữ liệu đọc quá lớn. Hãy thu gọn phạm vi." }));
    const value = session();
    get.mockResolvedValue(answer(value.getSnapshot().sessionId));
    value.setDraft("Phân tích");
    const sending = value.send();
    await flush();
    expect(value.getSnapshot().notice).toBe("Dữ liệu đọc quá lớn. Hãy thu gọn phạm vi.");
    expect(value.getSnapshot().activeTurnId).toBe(turnId);
    await vi.advanceTimersByTimeAsync(1000);
    await sending;
    expect(get).toHaveBeenCalledOnce();
    expect(create).toHaveBeenCalledOnce();
    expect(value.getSnapshot().turnStatus).toBe("succeeded");
  });
});

describe("chat turn lifecycle", () => {
  it("creates a turn and accepts its SSE completion once", async () => {
    const value = session();
    watch.mockImplementation(async (_client, _id, onTurn) => {
      onTurn(answer(value.getSnapshot().sessionId));
    });
    value.setDraft("Phân tích dự án");
    await value.send();
    expect(create).toHaveBeenCalledTimes(1);
    expect(watch).toHaveBeenCalledTimes(1);
    expect(get).not.toHaveBeenCalled();
    expect(value.getSnapshot()).toMatchObject({
      activeTurnId: null,
      sending: false,
      turnStatus: "succeeded",
    });
    expect(value.getSnapshot().entries.map((entry) => entry.text)).toEqual([
      "Phân tích dự án",
      "Đã phân tích",
    ]);
  });
  it("retries the same uncertain submission with the same key and payload", async () => {
    const value = session();
    create
      .mockRejectedValueOnce(
        new ApiError({ status: 0, message: "Mất kết nối" }),
      )
      .mockImplementationOnce(async (_client, input) =>
        answer(input.session_id),
      );
    value.setDraft("Tạo công việc");
    await value.send();
    expect(value.getSnapshot().retryable).toBe(true);
    const first = create.mock.calls[0];
    const persisted = readChat(userId, projectId);
    expect(persisted?.pending?.key).toBe(first[2]);
    await value.retry();
    const second = create.mock.calls[1];
    expect(second[1]).toEqual(first[1]);
    expect(second[2]).toBe(first[2]);
    expect(
      value.getSnapshot().entries.filter((entry) => entry.role === "user"),
    ).toHaveLength(1);
    expect(readChat(userId, projectId)?.pending).toBeNull();
  });
  it("times out a stalled submission while preserving its idempotency key for retry", async () => {
    vi.useFakeTimers();
    create.mockImplementationOnce((_client, input, _key, signal) =>
      blockUntilAbort(signal!).then(() => answer(input.session_id)),
    );
    const value = session();
    value.setDraft("Yêu cầu chưa xác nhận");
    const sending = value.send();
    await flush();
    await vi.advanceTimersByTimeAsync(CHAT_HTTP_TIMEOUT_MS);
    await sending;
    expect(value.getSnapshot()).toMatchObject({
      sending: false,
      retryable: true,
    });
    expect(create.mock.calls[0][3]?.aborted).toBe(true);
    create.mockImplementationOnce(async (_client, input) =>
      answer(input.session_id),
    );
    await value.retry();
    expect(create.mock.calls[1][2]).toBe(create.mock.calls[0][2]);
    expect(create.mock.calls[1][1]).toEqual(create.mock.calls[0][1]);
  });
  it("aborts a stalled SSE connection and reconciles via GET without a new POST", async () => {
    vi.useFakeTimers();
    const value = session();
    get.mockResolvedValue(answer(value.getSnapshot().sessionId));
    value.setDraft("Phân tích");
    const sending = value.send();
    await flush();
    expect(watch).toHaveBeenCalledOnce();
    const streamSignal = watch.mock.calls[0][3];
    await vi.advanceTimersByTimeAsync(CHAT_STREAM_WINDOW_MS + 1000);
    await sending;
    expect(streamSignal.aborted).toBe(true);
    expect(get).toHaveBeenCalledTimes(1);
    expect(create).toHaveBeenCalledTimes(1);
    expect(value.getSnapshot().turnStatus).toBe("succeeded");
  });
  it("bounds fallback failures and lets retry GET the existing turn", async () => {
    vi.useFakeTimers();
    const value = session();
    watch.mockResolvedValue();
    get.mockRejectedValue(new ApiError({ status: 0, message: "Mất kết nối" }));
    value.setDraft("Phân tích");
    const sending = value.send();
    await flush();
    await vi.advanceTimersByTimeAsync(3000);
    await sending;
    expect(get).toHaveBeenCalledTimes(3);
    expect(value.getSnapshot()).toMatchObject({
      retryable: true,
      activeTurnId: turnId,
    });
    get.mockResolvedValueOnce(answer(value.getSnapshot().sessionId));
    await value.retry();
    expect(create).toHaveBeenCalledTimes(1);
    expect(get).toHaveBeenCalledTimes(4);
    expect(value.getSnapshot().turnStatus).toBe("succeeded");
  });
  it("reuses a persisted uncertain key and payload after reload", async () => {
    const pending = {
      key: "persisted-intent",
      input: {
        project_id: projectId,
        session_id: sessionId,
        message: "Yêu cầu chưa rõ kết quả",
        history: [],
      },
    };
    writeChat(
      saved({
        pending,
        entries: [{ id: "u", role: "user", text: pending.input.message }],
      }),
    );
    create.mockResolvedValue(answer(sessionId));
    const value = session();
    expect(create).not.toHaveBeenCalled();
    await value.retry();
    expect(create).toHaveBeenCalledWith(
      client,
      pending.input,
      pending.key,
      expect.any(AbortSignal),
    );
    expect(
      value.getSnapshot().entries.filter((entry) => entry.role === "user"),
    ).toHaveLength(1);
  });
  it("restores an active turn by GET without a new POST", async () => {
    writeChat(
      saved({
        activeTurnId: turnId,
        entries: [{ id: "u", role: "user", text: "Yêu cầu trước" }],
      }),
    );
    get.mockResolvedValue(answer(sessionId));
    const value = session();
    await vi.waitFor(() =>
      expect(value.getSnapshot().turnStatus).toBe("succeeded"),
    );
    expect(get).toHaveBeenCalledWith(client, turnId, expect.any(AbortSignal));
    expect(create).not.toHaveBeenCalled();
  });
  it("keeps the live stream when the panel is hidden", async () => {
    const value = session();
    value.setOpen(true);
    value.setDraft("Phân tích");
    const sending = value.send();
    await vi.waitFor(() => expect(watch).toHaveBeenCalledOnce());
    const streamSignal = watch.mock.calls[0][3];
    value.setOpen(false);
    expect(streamSignal.aborted).toBe(false);
    expect(value.getSnapshot().activeTurnId).toBe(turnId);
    value.dispose();
    await sending;
  });
  it("ignores late SSE completion after cancelling and honors the cancellation response", async () => {
    const stream = deferred<void>();
    watch.mockReturnValue(stream.promise);
    const value = session();
    value.setDraft("Phân tích");
    const sending = value.send();
    await vi.waitFor(() => expect(watch).toHaveBeenCalledOnce());
    const [, , lateStatus, signal] = watch.mock.calls[0];
    cancel.mockResolvedValue(
      turn(value.getSnapshot().sessionId, { status: "cancelled" }),
    );
    await value.cancel();
    expect(signal.aborted).toBe(true);
    lateStatus(answer(value.getSnapshot().sessionId, "Phản hồi đến muộn"));
    stream.resolve();
    await sending;
    expect(value.getSnapshot().turnStatus).toBe("cancelled");
    expect(
      value
        .getSnapshot()
        .entries.some((entry) => entry.text === "Phản hồi đến muộn"),
    ).toBe(false);
    expect(create).toHaveBeenCalledTimes(1);
  });
  it("accepts a completion that wins the server-side cancel race", async () => {
    const value = session();
    value.setDraft("Phân tích");
    const sending = value.send();
    await vi.waitFor(() => expect(watch).toHaveBeenCalledOnce());
    cancel.mockResolvedValue(
      answer(value.getSnapshot().sessionId, "Đã xong trước khi hủy"),
    );
    await value.cancel();
    await sending;
    expect(value.getSnapshot().turnStatus).toBe("succeeded");
    expect(value.getSnapshot().entries.at(-1)?.text).toBe(
      "Đã xong trước khi hủy",
    );
  });
  it.each(["AUTHENTICATION_REQUIRED", "TARGET_ACCESS_DENIED", "CHAT_TURN_NOT_FOUND", "PLAN_NOT_FOUND"])(
    "clears private content immediately on SSE %s",
    async (code) => {
      const value = session();
      watch.mockRejectedValue(
        new ApiError({ status: 0, code, message: "Không có quyền" }),
      );
      value.setDraft("Thông tin riêng tư");
      await value.send();
      expect(value.getSnapshot().entries).toEqual([]);
      expect(value.getSnapshot()).toMatchObject({
        draft: "",
        activeTurnId: null,
        retryable: false,
      });
      expect(readChat(userId, projectId)).toBeNull();
      expect(get).not.toHaveBeenCalled();
      expect(value.getSnapshot().notice).toBe(code === "AUTHENTICATION_REQUIRED"
        ? "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục."
        : "Không thể tiếp tục cuộc trò chuyện này. Hãy kiểm tra quyền truy cập và mở lại dự án.");
    },
  );
  it.each(["user", "project"])(
    "clears prior storage and ignores late requests on %s switch",
    async (scope) => {
      const request = deferred<ChatTurnResponse>();
      create.mockReturnValue(request.promise);
      const previous = session();
      previous.setDraft("Thông tin người trước");
      const sending = previous.send();
      const oldSessionId = previous.getSnapshot().sessionId;
      previous.dispose();
      const next =
        scope === "user" ? session("user-2") : session(userId, otherId);
      next.setDraft("Phiên mới");
      request.resolve(answer(oldSessionId, "Kết quả riêng tư đến muộn"));
      await sending;
      await flush();
      expect(readChat(userId, projectId)).toBeNull();
      expect(next.getSnapshot().entries).toEqual([]);
      expect(next.getSnapshot().draft).toBe("Phiên mới");
      expect(watch).not.toHaveBeenCalled();
      expect(localStorage).toHaveLength(0);
    },
  );
  it.each(["project", "session", "turn"])(
    "rejects an SSE response with the wrong %s scope",
    async (scope) => {
      vi.useFakeTimers();
      const value = session();
      const response = answer(value.getSnapshot().sessionId, "Sai phạm vi");
      if (scope === "project") response.project_id = otherId;
      if (scope === "session") response.session_id = otherId;
      if (scope === "turn") response.turn_id = otherId;
      watch.mockImplementation(async (_client, _id, onTurn) => {
        onTurn(response);
      });
      value.setDraft("Phân tích");
      const sending = value.send();
      await flush();
      expect(
        value
          .getSnapshot()
          .entries.some((entry) => entry.text === "Sai phạm vi"),
      ).toBe(false);
      value.dispose();
      await sending;
    },
  );
});

describe("plan restoration and identity", () => {
  it("restores a saved plan after StrictMode start-dispose-start and ignores the aborted response", async () => {
    writeChat(
      saved({
        entries: [{ id: "entry", role: "assistant", text: "Kế hoạch", planId }],
      }),
    );
    const first = deferred<PublicChatPlan>();
    getPlan.mockReturnValueOnce(first.promise).mockResolvedValueOnce(plan());
    const value = session();
    value.dispose();
    value.start();
    await vi.waitFor(() =>
      expect(value.getSnapshot().entries[0]?.result?.kind).toBe("plan"),
    );
    expect(getPlan).toHaveBeenCalledTimes(2);
    first.resolve(plan({ project_id: otherId }));
    await flush();
    expect(value.getSnapshot().notice).toBeNull();
    expect(value.getSnapshot().entries[0].result).toMatchObject({
      kind: "plan",
      plan: { plan_id: planId, project_id: projectId },
    });
    expect(create).not.toHaveBeenCalled();
  });
  it("preserves a pending key in storage after StrictMode lifecycle replay", async () => {
    const pending = {
      key: "uncertain-intent",
      input: {
        project_id: projectId,
        session_id: sessionId,
        message: "Yêu cầu cũ",
        history: [],
      },
    };
    writeChat(
      saved({
        pending,
        entries: [{ id: "u", role: "user", text: "Yêu cầu cũ" }],
      }),
    );
    const value = session();
    value.dispose();
    value.start();
    await flush();
    expect(readChat(userId, projectId)?.pending).toEqual(pending);
    expect(create).not.toHaveBeenCalled();
  });
  it.each(["project", "id"])(
    "rejects restored plans with a wrong %s",
    async (scope) => {
      writeChat(
        saved({
          entries: [
            { id: "entry", role: "assistant", text: "Kế hoạch", planId },
          ],
        }),
      );
      getPlan.mockResolvedValue(
        plan(
          scope === "project" ? { project_id: otherId } : { plan_id: otherId },
        ),
      );
      const value = session();
      await vi.waitFor(() => expect(value.getSnapshot().notice).not.toBeNull());
      expect(value.getSnapshot().entries[0].result).toBeUndefined();
    },
  );
  it.each(["project", "id"])(
    "rejects a reload response with a wrong %s",
    async (scope) => {
      const value = session();
      create.mockImplementationOnce(async (_client, input) =>
        turn(input.session_id, {
          status: "succeeded",
          result: { kind: "plan", message: "Kế hoạch", plan: plan() },
        }),
      );
      value.setDraft("Lập kế hoạch");
      await value.send();
      const entry = value.getSnapshot().entries.at(-1)!;
      getPlan.mockResolvedValue(
        plan(
          scope === "project" ? { project_id: otherId } : { plan_id: otherId },
        ),
      );
      await expect(value.reload(entry.id, plan())).rejects.toThrow();
      expect(value.getSnapshot().entries.at(-1)?.result).toMatchObject({
        kind: "plan",
        plan: { plan_id: planId, project_id: projectId },
      });
    },
  );
  it("rejects a revision with the wrong parent identity", async () => {
    const value = session();
    create.mockImplementationOnce(async (_client, input) =>
      turn(input.session_id, {
        status: "succeeded",
        result: { kind: "plan", message: "Kế hoạch", plan: plan() },
      }),
    );
    value.setDraft("Lập kế hoạch");
    await value.send();
    revise.mockResolvedValue(
      plan({ plan_id: otherId, parent_plan_id: otherId, version: 2 }),
    );
    await expect(
      value.revise(
        value.getSnapshot().entries.at(-1)!.id,
        plan(),
        plan().actions,
      ),
    ).rejects.toThrow();
    expect(value.getSnapshot().entries.at(-1)?.result).toMatchObject({
      kind: "plan",
      plan: { plan_id: planId, version: 1 },
    });
  });
});

describe("bounded browser persistence", () => {
  it("trims an oversized transcript while preserving uncertain submission identity", () => {
    const pending = {
      key: "same-intent",
      input: {
        project_id: projectId,
        session_id: sessionId,
        message: "Yêu cầu chờ",
        history: [],
      },
    };
    const entries: SavedChat["entries"] = Array.from(
      { length: 40 },
      (_, i) => ({
        id: String(i),
        role: i % 2 ? "assistant" : "user",
        text: "a".repeat(32000),
      }),
    );
    expect(writeChat(saved({ entries, pending, activeTurnId: turnId }))).toBe(
      true,
    );
    const restored = readChat(userId, projectId);
    expect(restored).not.toBeNull();
    expect(restored?.pending).toEqual(pending);
    expect(restored?.activeTurnId).toBe(turnId);
    expect(restored?.entries.length).toBeLessThan(entries.length);
    expect(restored?.entries.at(-1)?.id).toBe("39");
  });
  it.each(["project", "session"])(
    "does not load pending submissions for another %s",
    (scope) => {
      const key = `utask.agent-chat.${userId}.${projectId}`;
      const pending = {
        key: "same-intent",
        input: {
          project_id: scope === "project" ? otherId : projectId,
          session_id: scope === "session" ? otherId : sessionId,
          message: "Yêu cầu",
          history: [],
        },
      };
      sessionStorage.setItem(key, JSON.stringify(saved({ pending })));
      expect(readChat(userId, projectId)).toBeNull();
      expect(sessionStorage.getItem(key)).toBeNull();
    },
  );
});

describe("chat plan apply and receipt reconciliation", () => {
  function planFixture() {
    return {
      plan_id: planId,
      project_id: projectId,
      version: 1,
      digest: "a".repeat(64),
      actions: [
        {
          action_id: "t1",
          depends_on: [],
          type: "create_task" as const,
          fields: { title: "Tạo task mới" },
        },
      ],
      snapshots: [],
      source_versions: [],
      parent_plan_id: null,
      created_at: new Date().toISOString(),
      expires_at: new Date(Date.now() + 300_000).toISOString(),
    };
  }

  function receiptFixture() {
    return {
      plan_id: planId,
      project_id: projectId,
      version: 1,
      digest: "a".repeat(64),
      applied_at: new Date().toISOString(),
      board_revision: 5,
      applied_count: 1,
      results: [
        {
          action_id: "t1",
          type: "create_task" as const,
          resource_type: "task" as const,
          resource_id: "00000000-0000-4000-8000-000000000099",
          version: 1,
          task_code: "AIP-5",
          title: "Tạo task mới",
        },
      ],
    };
  }

  it("reuses the same Idempotency-Key across retries and persists applied receipt", async () => {
    const onPlanApplied = vi.fn();
    const p = planFixture();
    const r = receiptFixture();
    create.mockImplementationOnce(async (_c, input) =>
      turn(input.session_id, {
        status: "succeeded",
        result: { kind: "plan", message: "Kế hoạch", plan: p },
      }),
    );

    const value = session();
    value.setCallbacks({ onPlanApplied });
    value.setDraft("Tạo task");
    await value.send();
    const entryId = value.getSnapshot().entries.at(-1)!.id;

    applyPlan
      .mockRejectedValueOnce(new ApiError({ status: 0, message: "Mất kết nối" }))
      .mockResolvedValueOnce(r);

    await expect(value.apply(entryId, p)).rejects.toThrow("Chưa thể kết nối");
    expect(readChat(userId, projectId)?.pendingApply?.idempotencyKey).toBe(
      applyPlan.mock.calls[0][3],
    );

    const committed = await value.apply(entryId, p);
    expect(committed).toEqual(r);
    expect(applyPlan.mock.calls[1][3]).toBe(applyPlan.mock.calls[0][3]);
    expect(value.getSnapshot().entries.at(-1)?.applied).toEqual(r);
    expect(readChat(userId, projectId)?.pendingApply).toBeNull();
    expect(onPlanApplied).toHaveBeenCalledWith(r);
  });

  it("keeps chat entries intact on 403/409 and notifies workspace stale on VERSION_CONFLICT", async () => {
    const onWorkspaceStale = vi.fn();
    const p = planFixture();
    create.mockImplementationOnce(async (_c, input) =>
      turn(input.session_id, {
        status: "succeeded",
        result: { kind: "plan", message: "Kế hoạch", plan: p },
      }),
    );
    const value = session();
    value.setCallbacks({ onWorkspaceStale });
    value.setDraft("Sửa");
    await value.send();
    const entryId = value.getSnapshot().entries.at(-1)!.id;

    applyPlan.mockRejectedValueOnce(
      new ApiError({
        status: 403,
        code: "LEADER_PERMISSION_REQUIRED",
        message: "Chỉ trưởng nhóm mới được phép.",
      }),
    );
    await expect(value.apply(entryId, p)).rejects.toThrow("quyền áp dụng");
    expect(value.getSnapshot().entries).toHaveLength(2);

    applyPlan.mockRejectedValueOnce(
      new ApiError({
        status: 409,
        code: "VERSION_CONFLICT",
        message: "Xung đột phiên bản",
      }),
    );
    await expect(value.apply(entryId, p)).rejects.toThrow("Dữ liệu dự án đã thay đổi");
    expect(onWorkspaceStale).toHaveBeenCalledTimes(1);
    expect(value.getSnapshot().entries).toHaveLength(2);
  });

  it("reconciles AI_OPERATION_CONFLICT cleanly via receipt lookup", async () => {
    const p = planFixture();
    const r = receiptFixture();
    const onPlanApplied = vi.fn();
    create.mockImplementationOnce(async (_c, input) =>
      turn(input.session_id, {
        status: "succeeded",
        result: { kind: "plan", message: "Kế hoạch", plan: p },
      }),
    );
    const value = session();
    value.setCallbacks({ onPlanApplied });
    value.setDraft("Áp dụng");
    await value.send();
    const entryId = value.getSnapshot().entries.at(-1)!.id;

    applyPlan.mockRejectedValueOnce(
      new ApiError({
        status: 409,
        code: "AI_OPERATION_CONFLICT",
        message: "Đã áp dụng trước đó",
      }),
    );
    getReceipt.mockResolvedValueOnce(r);
    const result = await value.apply(entryId, p);
    expect(result).toEqual(r);
    expect(getReceipt).toHaveBeenCalledTimes(1);
    expect(value.getSnapshot().entries.at(-1)?.applied).toEqual(r);
    expect(onPlanApplied).toHaveBeenCalledWith(r);
  });

  it("displays safe server error messages on failed turns instead of hiding them", async () => {
    const value = session();
    create.mockImplementationOnce(async (_c, input) =>
      turn(input.session_id, {
        status: "failed",
        error: {
          code: "PROVIDER_UNAVAILABLE",
          message: "Chưa lấy được dữ liệu cần thiết để phân tích.",
          retryable: false,
        },
      }),
    );
    value.setDraft("Chọn Nam");
    await value.send();
    expect(value.getSnapshot().turnStatus).toBe("failed");
    expect(value.getSnapshot().entries.at(-1)).toMatchObject({
      role: "assistant",
      error: true,
      text: "Chưa lấy được dữ liệu cần thiết để phân tích.",
    });

    create.mockImplementationOnce(async (_c, input) =>
      turn(input.session_id, {
        status: "failed",
        error: {
          code: "PROVIDER_UNAVAILABLE",
          message: "Traceback (most recent call last): internal error",
          retryable: false,
        },
      }),
    );
    value.setDraft("Thử lại");
    await value.send();
    expect(value.getSnapshot().entries.at(-1)?.text).toBe(
      "Dữ liệu hoặc dịch vụ phân tích hiện chưa sẵn sàng. Bạn có thể thử lại sau.",
    );
  });
});

describe("manual turn retry metadata", () => {
  it("retries a failed turn with a new key and the original snapshot without duplicate history", async () => {
    create.mockImplementation(async (_client, input) =>
      turn(input.session_id, {
        status: "failed",
        error: { code: "PROVIDER_UNAVAILABLE", retryable: true },
      }),
    );
    const value = session();
    value.setDraft("Phân tích công việc");
    await value.send();
    expect(value.getSnapshot().retryable).toBe(true);
    const first = create.mock.calls[0];
    value.setDraft("Nội dung chưa gửi");
    const pending = deferred<ChatTurnResponse>();
    create.mockReturnValueOnce(pending.promise);
    const retry = value.retry();
    await value.retry();
    expect(create).toHaveBeenCalledTimes(2);
    expect(create.mock.calls[1][1]).toEqual(first[1]);
    expect(create.mock.calls[1][2]).not.toBe(first[2]);
    expect(
      value.getSnapshot().entries.filter((e) => e.role === "user"),
    ).toHaveLength(1);
    pending.resolve(answer(first[1].session_id));
    await retry;
    expect(value.getSnapshot().draft).toBe("Nội dung chưa gửi");
    expect(value.getSnapshot().entries.filter((e) => e.error)).toHaveLength(0);
  });
  it("restores a terminal retry after reload but waits for a click", async () => {
    create.mockImplementation(async (_client, input) =>
      turn(input.session_id, {
        status: "failed",
        error: { code: "PROVIDER_UNAVAILABLE", retryable: true },
      }),
    );
    const value = session();
    value.setDraft("Phân tích");
    await value.send();
    const restored = session();
    await flush();
    expect(create).toHaveBeenCalledTimes(1);
    expect(restored.getSnapshot().retryable).toBe(true);
    await restored.retry();
    expect(create).toHaveBeenCalledTimes(2);
  });
  it("does not retry an explicit non-retryable HTTP failure", async () => {
    create.mockRejectedValue(
      new ApiError({
        status: 503,
        code: "AUTH_UNAVAILABLE",
        message: "Chưa kiểm tra được phiên",
        retryable: false,
      }),
    );
    const value = session();
    value.setDraft("Phân tích");
    await value.send();
    expect(value.getSnapshot().retryable).toBe(false);
    expect(value.getSnapshot().entries).toHaveLength(1);
    await value.retry();
    expect(create).toHaveBeenCalledTimes(1);
  });
});

describe("retry lifecycle", () => {
  it("keeps the input snapshot after queued is accepted and retries only on a click", async () => {
    const value = session();
    value.setDraft("Phân tích công việc");
    void value.send();
    await flush();
    const first = create.mock.calls[0];
    expect(readChat(userId, projectId)?.pending).toBeNull();
    expect(readChat(userId, projectId)?.retrySubmission?.input).toEqual(
      first[1],
    );
    const push = watch.mock.calls[0][2];
    push(
      turn(first[1].session_id, {
        status: "failed",
        error: { retryable: true },
      }),
    );
    await flush();
    expect(value.getSnapshot().retryable).toBe(true);
    expect(create).toHaveBeenCalledTimes(1);
    create.mockImplementationOnce(async (_client, input) =>
      answer(input.session_id),
    );
    await value.retry();
    expect(create.mock.calls[1][1]).toEqual(first[1]);
    expect(create.mock.calls[1][2]).not.toBe(first[2]);
  });
  it("respects Retry-After for explicit HTTP retry and preserves the wait on reload", async () => {
    vi.useFakeTimers();
    create.mockRejectedValueOnce(
      new ApiError({
        status: 429,
        code: "RATE_LIMITED",
        message: "Hãy chờ",
        retryable: true,
        retryAfterSeconds: 5,
      }),
    );
    const value = session();
    value.setDraft("Phân tích");
    await value.send();
    const first = create.mock.calls[0];
    await value.retry();
    expect(create).toHaveBeenCalledTimes(1);
    const restored = session();
    await restored.retry();
    expect(create).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(5000);
    create.mockImplementationOnce(async (_client, input) =>
      answer(input.session_id),
    );
    await restored.retry();
    expect(create).toHaveBeenCalledTimes(2);
    expect(create.mock.calls[1][1]).toEqual(first[1]);
    expect(create.mock.calls[1][2]).not.toBe(first[2]);
  });
  it.each([false, undefined])(
    "does not offer terminal retry with metadata %s",
    async (retryable) => {
      create.mockImplementation(async (_client, input) =>
        turn(input.session_id, { status: "failed", error: { retryable } }),
      );
      const value = session();
      value.setDraft("Phân tích");
      await value.send();
      expect(value.getSnapshot().retryable).toBe(false);
      expect(readChat(userId, projectId)?.retrySubmission).toBeNull();
      await value.retry();
      expect(create).toHaveBeenCalledTimes(1);
    },
  );
  it.each([401, 403, 404])(
    "clears private data for confirmed terminal HTTP %s",
    async (status_code) => {
      create.mockImplementation(async (_client, input) =>
        turn(input.session_id, {
          status: "failed",
          error: { status_code, retryable: false },
        }),
      );
      const value = session();
      value.setDraft("Tin riêng tư");
      await value.send();
      expect(value.getSnapshot().entries).toHaveLength(0);
      expect(readChat(userId, projectId)).toBeNull();
    },
  );
  it("new sends replace terminal retry descriptors and sessions clear them", async () => {
    create.mockImplementation(async (_client, input) =>
      turn(input.session_id, { status: "failed", error: { retryable: true } }),
    );
    const value = session();
    value.setDraft("Yêu cầu đầu");
    await value.send();
    value.setDraft("Yêu cầu tiếp");
    await value.send();
    expect(readChat(userId, projectId)?.retrySubmission?.input.message).toBe(
      "Yêu cầu tiếp",
    );
    value.newSession();
    expect(readChat(userId, projectId)?.retrySubmission).toBeNull();
  });
});

it.each([
  ["RATE_LIMITED", "BUDGET_EXCEEDED", "thu gọn phạm vi"],
  ["BUDGET_EXCEEDED", "unrecognized_reason", "thu gọn phạm vi"],
  ["PROVIDER_UNAVAILABLE", "AUTH_UNAVAILABLE", "kiểm tra phiên đăng nhập"],
])(
  "uses known reason %s/%s without losing known codes",
  async (code, reason, expected) => {
    create.mockRejectedValueOnce(
      new ApiError({
        status: 503,
        code,
        reason,
        message: "",
        retryable: false,
      }),
    );
    const value = session();
    value.setDraft("Phân tích");
    await value.send();
    expect(value.getSnapshot().notice).toContain(expected);
  },
);

it("does not infer retry from a known legacy HTTP failure without metadata", async () => {
  create.mockRejectedValue(
    new ApiError({ status: 503, code: "CONTEXT_UNAVAILABLE", message: "" }),
  );
  const value = session();
  value.setDraft("Phân tích");
  await value.send();
  expect(value.getSnapshot().retryable).toBe(false);
  expect(readChat(userId, projectId)?.pending).toBeNull();
  await value.retry();
  expect(create).toHaveBeenCalledTimes(1);
});

it("restores a terminal retry delay and reads the reason from error details", async () => {
  vi.useFakeTimers();
  create.mockImplementationOnce(async (_client, input) =>
    turn(input.session_id, {
      status: "failed",
      error: {
        code: "PROVIDER_UNAVAILABLE",
        retryable: true,
        details: { reason: "AUTH_UNAVAILABLE", retry_after_seconds: 5 },
      },
    }),
  );
  const value = session();
  value.setDraft("Phân tích");
  await value.send();
  expect(value.getSnapshot().entries.at(-1)?.text).toContain(
    "kiểm tra phiên đăng nhập",
  );
  expect(value.getSnapshot().retryAt).toBe(Date.now() + 5000);
  const restored = session();
  expect(restored.getSnapshot().retryAt).toBe(value.getSnapshot().retryAt);
  await restored.retry();
  expect(create).toHaveBeenCalledTimes(1);
  await vi.advanceTimersByTimeAsync(5000);
  create.mockImplementationOnce(async (_client, input) =>
    answer(input.session_id),
  );
  await restored.retry();
  expect(create).toHaveBeenCalledTimes(2);
});

it("stops GET fallback immediately when retryable is false", async () => {
  vi.useFakeTimers();
  watch.mockResolvedValueOnce();
  get.mockRejectedValue(
    new ApiError({
      status: 503,
      code: "AUTH_UNAVAILABLE",
      message: "",
      retryable: false,
    }),
  );
  const value = session();
  value.setDraft("Phân tích");
  void value.send();
  await flush();
  await vi.advanceTimersByTimeAsync(1000);
  expect(get).toHaveBeenCalledTimes(1);
  expect(value.getSnapshot().retryable).toBe(false);
  await vi.advanceTimersByTimeAsync(5000);
  expect(get).toHaveBeenCalledTimes(1);
});

it("waits for Retry-After before manual reconciliation after a stream error", async () => {
  vi.useFakeTimers();
  watch.mockRejectedValueOnce(
    new ApiError({
      status: 503,
      code: "PROVIDER_UNAVAILABLE",
      message: "",
      retryable: true,
      retryAfterSeconds: 5,
    }),
  );
  const value = session();
  value.setDraft("Phân tích");
  await value.send();
  expect(get).not.toHaveBeenCalled();
  const restored = session();
  await flush();
  expect(restored.getSnapshot().notice).toContain("thời gian chờ");
  expect(get).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(4000);
  await restored.retry();
  expect(get).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(1000);
  get.mockResolvedValueOnce(answer(value.getSnapshot().sessionId));
  await restored.retry();
  expect(get).toHaveBeenCalledTimes(1);
  expect(create).toHaveBeenCalledTimes(1);
});

it("preserves terminal retry through StrictMode lifecycle replay", async () => {
  create.mockImplementationOnce(async (_client, input) =>
    turn(input.session_id, { status: "failed", error: { retryable: true } }),
  );
  const value = session();
  value.setDraft("Phân tích");
  await value.send();
  const input = create.mock.calls[0][1];
  value.dispose();
  value.start();
  await flush();
  expect(readChat(userId, projectId)?.retrySubmission?.input).toEqual(input);
  expect(create).toHaveBeenCalledTimes(1);
  create.mockImplementationOnce(async (_client, next) =>
    answer(next.session_id),
  );
  await value.retry();
  expect(create).toHaveBeenCalledTimes(2);
  expect(create.mock.calls[1][1]).toEqual(input);
});

it.each([
  ["BUDGET_EXCEEDED", null],
  ["CONTEXT_TOO_LARGE", null],
  ["RATE_LIMITED", "BUDGET_EXCEEDED"],
  ["BUDGET_EXCEEDED", "CONTEXT_INVALID"],
  ["CONTEXT_UNAVAILABLE", "CONTEXT_TOO_LARGE"],
])(
  "does not repeat input for %s/%s even if upstream retry metadata is true",
  async (code, reason) => {
    const value = session();
    create.mockRejectedValueOnce(
      new ApiError({ status: 429, code, reason, message: "", retryable: true }),
    );
    value.setDraft("Yêu cầu quá lớn");
    await value.send();
    expect(value.getSnapshot().retryable).toBe(false);
    create.mockImplementationOnce(async (_client, input) =>
      turn(input.session_id, {
        status: "failed",
        error: { code, reason, retryable: true },
      }),
    );
    value.setDraft("Yêu cầu khác");
    await value.send();
    expect(value.getSnapshot().retryable).toBe(false);
    expect(readChat(userId, projectId)?.retrySubmission).toBeNull();
  },
);

it("keeps the same POST key after an unreadable successful response and reload", async () => {
  create.mockRejectedValueOnce(
    new ApiError({
      status: 202,
      code: "INVALID_CHAT_RESPONSE",
      message: "Phản hồi chưa đọc được.",
    }),
  );
  const value = session();
  value.setDraft("Phân tích");
  await value.send();
  const first = create.mock.calls[0];
  expect(value.getSnapshot().retryable).toBe(true);
  const restored = session();
  expect(create).toHaveBeenCalledTimes(1);
  create.mockImplementationOnce(async (_client, input) =>
    answer(input.session_id),
  );
  await restored.retry();
  expect(create.mock.calls[1][1]).toEqual(first[1]);
  expect(create.mock.calls[1][2]).toBe(first[2]);
});

it("preserves queued input through StrictMode replay until GET reports a retryable failure", async () => {
  const value = session();
  value.setDraft("Phân tích công việc");
  void value.send();
  await flush();
  const first = create.mock.calls[0];
  get.mockResolvedValueOnce(
    turn(first[1].session_id, { status: "failed", error: { retryable: true } }),
  );
  value.dispose();
  value.start();
  await flush();
  expect(value.getSnapshot().retryable).toBe(true);
  expect(readChat(userId, projectId)?.retrySubmission?.input).toEqual(first[1]);
  create.mockImplementationOnce(async (_client, input) =>
    answer(input.session_id),
  );
  await value.retry();
  expect(create.mock.calls[1][1]).toEqual(first[1]);
  expect(create.mock.calls[1][2]).not.toBe(first[2]);
});

it("restores answer visualizations from sessionStorage on reload", () => {
  writeChat(
    saved({
      entries: [
        {
          id: "stats",
          role: "assistant",
          text: "Thống kê tiến độ",
          visualizations: [
            {
              type: "kpi_grid",
              title: "Tiến độ",
              items: [{ label: "Hoàn thành", value: 75, unit: "%" }],
            },
          ],
        },
      ],
    }),
  );
  const value = session();
  expect(value.getSnapshot().entries[0].result).toEqual({
    kind: "answer",
    message: "Thống kê tiến độ",
    visualizations: [
      {
        type: "kpi_grid",
        title: "Tiến độ",
        items: [{ label: "Hoàn thành", value: 75, unit: "%" }],
      },
    ],
  });
});
