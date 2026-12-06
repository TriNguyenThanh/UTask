import { afterEach, describe, expect, it, vi } from "vitest";

import { createApiClient } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import {
  cancelChatTurn,
  createChatTurn,
  getChatPlan,
  getChatTurn,
  reviseChatPlan,
  watchChatTurn,
} from "@/lib/api/chat/endpoints";
import {
  chatActionSchema,
  chatTurnResponseSchema,
  type ChatAction,
} from "@/lib/api/chat/dto";

const turnId = "00000000-0000-4000-8000-000000000001";
const projectId = "00000000-0000-4000-8000-000000000002";
const sessionId = "00000000-0000-4000-8000-000000000003";
const turn = {
  turn_id: turnId,
  project_id: projectId,
  session_id: sessionId,
  status: "queued",
  created_at: "2026-12-05T00:00:00Z",
  updated_at: "2026-12-05T00:00:00Z",
  expires_at: "2026-12-05T00:30:00Z",
};
const actions: ChatAction[] = [
  { action_id: "task1", type: "create_task", fields: { title: "Công việc" } },
];
const plan = {
  plan_id: turnId,
  project_id: projectId,
  version: 1,
  digest: "a".repeat(64),
  actions,
  created_at: turn.created_at,
  expires_at: turn.expires_at,
};
const json = (value: unknown, status = 200) =>
  new Response(JSON.stringify(value), {
    status,
    headers: { "content-type": "application/json" },
  });
function setup(responses: Response[]) {
  const fetchMock = vi.fn<typeof fetch>();
  for (const response of responses) fetchMock.mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", fetchMock);
  const client = createApiClient({
    baseUrl: "",
    getAccessToken: () => "token",
    onUnauthorized: vi.fn(),
  });
  return { client, fetchMock };
}
function sse(chunks: string[], cancel = vi.fn()) {
  const encoder = new TextEncoder();
  return new Response(
    new ReadableStream({
      start(controller) {
        chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)));
        controller.close();
      },
      cancel,
    }),
    { headers: { "content-type": "text/event-stream; charset=utf-8" } },
  );
}
afterEach(() => vi.unstubAllGlobals());

describe("chat HTTP transport", () => {
  it("sends plain JSON and idempotency key without an envelope", async () => {
    const { client, fetchMock } = setup([json(turn, 202)]);
    const input = {
      project_id: projectId,
      session_id: sessionId,
      message: "Xin chào",
      history: [],
    };
    await expect(createChatTurn(client, input, "intent-1")).resolves.toEqual(
      turn,
    );
    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/ai/v1/chat/turns");
    expect(options?.body).toBe(JSON.stringify(input));
    expect(new Headers(options?.headers).get("Idempotency-Key")).toBe(
      "intent-1",
    );
    expect(new Headers(options?.headers).get("Authorization")).toBe(
      "Bearer token",
    );
  });
  it("reads, cancels and revises through the documented routes", async () => {
    const { client, fetchMock } = setup([
      json(turn),
      json({ ...turn, status: "cancelled" }),
      json(plan),
      json({ ...plan, version: 2 }),
    ]);
    const controller = new AbortController();
    await getChatTurn(client, turnId, controller.signal);
    await expect(cancelChatTurn(client, turnId)).resolves.toMatchObject({
      status: "cancelled",
    });
    await expect(getChatPlan(client, turnId)).resolves.toEqual(plan);
    await expect(
      reviseChatPlan(client, turnId, actions),
    ).resolves.toMatchObject({ version: 2 });
    expect(fetchMock.mock.calls[0][1]?.signal).toBe(controller.signal);
    expect(fetchMock.mock.calls[1][0]).toBe(
      `/api/ai/v1/chat/turns/${turnId}/cancel`,
    );
    expect(fetchMock.mock.calls[1][1]?.method).toBe("POST");
    expect(fetchMock.mock.calls[3][0]).toBe(
      `/api/ai/v1/chat/plans/${turnId}/revisions`,
    );
    expect(fetchMock.mock.calls[3][1]?.body).toBe(JSON.stringify({ actions }));
  });
  it("rejects malformed responses and preserves business error codes", async () => {
    const { client } = setup([
      json({ success: true, data: turn }),
      json(
        {
          error: {
            code: "CHAT_TURN_EXPIRED",
            message: "Lượt hội thoại đã hết hạn.",
            details: {},
          },
        },
        409,
      ),
    ]);
    await expect(getChatTurn(client, turnId)).rejects.toMatchObject({
      code: "INVALID_CHAT_RESPONSE",
    });
    await expect(getChatTurn(client, turnId)).rejects.toMatchObject({
      status: 409,
      code: "CHAT_TURN_EXPIRED",
    });
  });
  it("accepts all seven action variants and rejects unknown variants", () => {
    const target = { kind: "sprint", sprint_id: turnId, version: 1 };
    const variants = [
      ...actions,
      {
        action_id: "b",
        type: "update_task",
        target: { kind: "task", task_id: turnId, version: 1 },
        fields: { title: "Sửa" },
      },
      { action_id: "c", type: "create_sprint", fields: { name: "Sprint" } },
      {
        action_id: "d",
        type: "update_sprint",
        target,
        fields: { goal: "Mục tiêu" },
      },
      { action_id: "e", type: "start_sprint", target },
      {
        action_id: "f",
        type: "complete_sprint",
        target,
        unfinished_tasks: "backlog",
      },
      {
        action_id: "g",
        type: "add_comment",
        target: { kind: "project", project_id: projectId },
        content_html: "<b>Ý kiến</b>",
      },
    ];
    expect(
      variants.every((action) => chatActionSchema.safeParse(action).success),
    ).toBe(true);
    expect(
      chatActionSchema.safeParse({ action_id: "x", type: "delete_task" })
        .success,
    ).toBe(false);
    // AI serializes plans with exclude_unset: default kind may be absent.
    expect(
      chatActionSchema.safeParse({
        action_id: "h",
        type: "start_sprint",
        target: { sprint_id: turnId, version: 1 },
      }).success,
    ).toBe(true);
  });
});

describe("chat SSE transport", () => {
  it("parses chunk boundaries, CRLF, multiline data, Unicode and heartbeat once", async () => {
    const value = {
      ...turn,
      status: "succeeded",
      result: { kind: "answer", message: "Chào bạn" },
    };
    const body = `: heartbeat\r\n\r\nevent: status\r\ndata: ${JSON.stringify(value, null, 2).split("\n").join("\r\ndata: ")}\r\n\r\n`;
    const { client, fetchMock } = setup([sse([...body])]);
    const onTurn = vi.fn();
    await watchChatTurn(client, turnId, onTurn, new AbortController().signal);
    expect(onTurn).toHaveBeenCalledExactlyOnceWith(value);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toBe(`/api/ai/v1/chat/turns/${turnId}/events`);
    expect(new Headers(options?.headers).get("Accept")).toBe(
      "text/event-stream",
    );
    expect(new Headers(options?.headers).get("Authorization")).toBe(
      "Bearer token",
    );
  });
  it("decodes UTF-8 split inside a multibyte character", async () => {
    const value = {
      ...turn,
      result: { kind: "answer", message: "Tiếng Việt" },
    };
    const bytes = new TextEncoder().encode(
      `event: status\ndata: ${JSON.stringify(value)}\n\n`,
    );
    const response = new Response(
      new ReadableStream({
        start(controller) {
          for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
          controller.close();
        },
      }),
      { headers: { "content-type": "text/event-stream" } },
    );
    const { client } = setup([response]);
    const onTurn = vi.fn();
    await watchChatTurn(client, turnId, onTurn, new AbortController().signal);
    expect(onTurn).toHaveBeenCalledExactlyOnceWith(value);
  });
  it("bounds incomplete event data and cleans up its reader", async () => {
    const cancel = vi.fn();
    const response = new Response(
      new ReadableStream({
        start(controller) {
          controller.enqueue(
            new TextEncoder().encode("data: " + "x".repeat(32 * 1024 * 1024)),
          );
        },
        cancel,
      }),
      { headers: { "content-type": "text/event-stream" } },
    );
    const { client } = setup([response]);
    await expect(
      watchChatTurn(client, turnId, vi.fn(), new AbortController().signal),
    ).rejects.toMatchObject({ code: "INVALID_CHAT_RESPONSE" });
    expect(cancel).toHaveBeenCalledTimes(1);
    expect(response.body?.locked).toBe(false);
  });
  it("discards incomplete events at EOF", async () => {
    const { client } = setup([
      sse([`event: status\ndata: ${JSON.stringify(turn)}\n`]),
    ]);
    const onTurn = vi.fn();
    await watchChatTurn(client, turnId, onTurn, new AbortController().signal);
    expect(onTurn).not.toHaveBeenCalled();
  });
  it.each([
    ["AUTHENTICATION_REQUIRED", 401],
    ["TARGET_ACCESS_DENIED", 403],
    ["CHAT_TURN_NOT_FOUND", 404],
    ["PROVIDER_UNAVAILABLE", 0],
  ])("maps SSE %s to status %s and preserves error fields", async (code, status) => {
    const message = "Bạn không có quyền truy cập.";
    const { client } = setup([
      sse([
        `event: error\ndata: ${JSON.stringify({ code, message })}\n\n`,
      ]),
    ]);
    const promise = watchChatTurn(
      client,
      turnId,
      vi.fn(),
      new AbortController().signal,
    );
    await expect(promise).rejects.toBeInstanceOf(ApiError);
    await expect(promise).rejects.toMatchObject({ code, status, message });
  });
  it("rejects invalid JSON, status and mismatched turns without notifying UI", async () => {
    for (const payload of [
      "{",
      JSON.stringify({ ...turn, status: "unknown" }),
      JSON.stringify({ ...turn, turn_id: sessionId }),
    ]) {
      const { client } = setup([sse([`event: status\ndata: ${payload}\n\n`])]);
      const onTurn = vi.fn();
      await expect(
        watchChatTurn(client, turnId, onTurn, new AbortController().signal),
      ).rejects.toMatchObject({ code: "INVALID_CHAT_RESPONSE" });
      expect(onTurn).not.toHaveBeenCalled();
    }
  });
  it("rejects a JSON response in place of SSE", async () => {
    const { client } = setup([json(turn)]);
    await expect(
      watchChatTurn(client, turnId, vi.fn(), new AbortController().signal),
    ).rejects.toMatchObject({ code: "INVALID_CHAT_RESPONSE" });
  });
  it("cancels the reader on abort and preserves AbortError", async () => {
    const cancel = vi.fn();
    const response = new Response(new ReadableStream({ cancel }), {
      headers: { "content-type": "text/event-stream" },
    });
    const { client } = setup([response]);
    const controller = new AbortController();
    const promise = watchChatTurn(client, turnId, vi.fn(), controller.signal);
    await vi.waitFor(() => expect(response.body?.locked).toBe(true));
    controller.abort();
    await expect(promise).rejects.toMatchObject({ name: "AbortError" });
    expect(cancel).toHaveBeenCalledTimes(1);
    expect(response.body?.locked).toBe(false);
  });
});


describe("chat error metadata", () => {
  it.each([true, false, null])("retains SSE metadata including retryable %s", async (retryable) => {
    const payload = { code: "AUTH_UNAVAILABLE", message: "Chưa thể xác minh phiên.", status_code: 503, retryable, request_id: "request-id", reason: "identity_timeout", details: { reason: "fallback", retry_after_seconds: 7, private: "hidden" } };
    const { client } = setup([sse([`event: error\ndata: ${JSON.stringify(payload)}\n\n`])]);
    await expect(watchChatTurn(client, turnId, vi.fn(), new AbortController().signal)).rejects.toMatchObject({ status: 503, code: payload.code, message: payload.message, retryable, requestId: "request-id", reason: "identity_timeout", retryAfterSeconds: 7, details: [] });
  });

  it.each([undefined, 200, 600, 401.5, "401"])("falls back to legacy status for invalid SSE status %s", async (status_code) => {
    const { client } = setup([sse([`event: error\ndata: ${JSON.stringify({ code: "TARGET_ACCESS_DENIED", message: "Không có quyền.", status_code, retryable: "false", details: [{ field: "title", issue: "Bắt buộc." }] })}\n\n`])]);
    await expect(watchChatTurn(client, turnId, vi.fn(), new AbortController().signal)).rejects.toMatchObject({ status: 403, retryable: null, reason: null, details: [{ field: "title", issue: "Bắt buộc." }], fieldErrors: { title: ["Bắt buộc."] } });
  });

  it("types turn errors while accepting older and extended payloads", async () => {
    const error = { code: "PROVIDER_UNAVAILABLE", message: "Chưa thể xử lý.", retryable: false, request_id: "req", status_code: 503, details: { reason: "provider" }, extension: "compatible" };
    const { client } = setup([json({ ...turn, status: "failed", error }), json({ ...turn, status: "failed", error: { message: "Lỗi cũ." } })]);
    await expect(getChatTurn(client, turnId)).resolves.toMatchObject({ error });
    await expect(getChatTurn(client, turnId)).resolves.toMatchObject({ error: { message: "Lỗi cũ." } });
  });
});


it("prefers SSE response request id and honors explicit status before legacy code mapping", async () => {
  const response = sse([`event: error\ndata: ${JSON.stringify({ code: "AUTHENTICATION_REQUIRED", message: "Chưa thể xác minh phiên.", status_code: 503, request_id: "body-id", details: { reason: "identity_timeout" } })}\n\n`]);
  response.headers.set("x-request-id", "header-id");
  const { client } = setup([response]);
  await expect(watchChatTurn(client, turnId, vi.fn(), new AbortController().signal)).rejects.toMatchObject({ status: 503, requestId: "header-id", reason: "identity_timeout", retryable: null });
});


it.each([
  ["4", 4],
  ["Wed, 21 Oct 2015 07:28:00 GMT", 9],
  ["invalid", 9],
])("uses the shared Retry-After header policy for SSE errors: %s", async (header, expectedDelay) => {
  const response = sse([
    `event: error\ndata: ${JSON.stringify({
      code: "RATE_LIMIT_EXCEEDED",
      message: "Vui lòng chờ trước khi gửi lại.",
      retryable: true,
      details: { retry_after_seconds: 9 },
    })}\n\n`,
  ]);
  response.headers.set("Retry-After", header);
  const { client } = setup([response]);
  await expect(
    watchChatTurn(client, turnId, vi.fn(), new AbortController().signal),
  ).rejects.toMatchObject({ retryAfterSeconds: expectedDelay });
});

it("validates answer visualizations and rejects malformed dimensions in chatTurnResponseSchema", () => {
  const valid = chatTurnResponseSchema.safeParse({
    ...turn,
    status: "succeeded",
    result: {
      kind: "answer",
      message: "Thống kê tiến độ.",
      visualizations: [
        {
          type: "chart",
          chart_kind: "bar",
          title: "Công việc theo Sprint",
          unit: "việc",
          categories: ["Sprint 1", "Sprint 2"],
          series: [{ name: "Công việc", values: [5, 3], tone: "primary" }],
        },
      ],
    },
  });
  expect(valid.success).toBe(true);

  const mismatched = chatTurnResponseSchema.safeParse({
    ...turn,
    status: "succeeded",
    result: {
      kind: "answer",
      message: "Thống kê tiến độ.",
      visualizations: [
        {
          type: "chart",
          chart_kind: "bar",
          title: "Sai độ dài",
          categories: ["Sprint 1", "Sprint 2"],
          series: [{ name: "Công việc", values: [5] }],
        },
      ],
    },
  });
  expect(mismatched.success).toBe(false);
});
