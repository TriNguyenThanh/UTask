import { z } from "zod";

import { parseRetryAfter, type ApiClient } from "@/lib/api/client";
import { ApiError, parseApiErrorMetadata } from "@/lib/api/errors";
import { ROOT as WORK_ROOT } from "@/lib/api/work/endpoints.shared";
import {
  applyChatPlanResultSchema,
  chatTurnResponseSchema,
  publicChatPlanSchema,
  type ApplyChatPlanInput,
  type ApplyChatPlanResult,
  type ChatAction,
  type ChatTurnInput,
  type ChatTurnResponse,
} from "@/lib/api/chat/dto";

const base = "/api/ai/v1/chat";
const malformed = () =>
  new ApiError({
    status: 200,
    code: "INVALID_CHAT_RESPONSE",
    message: "Phản hồi hội thoại không hợp lệ. Vui lòng tải lại hội thoại.",
  });
function parse<T>(schema: z.ZodType<T>, payload: unknown): T {
  const result = schema.safeParse(payload);
  if (!result.success) throw malformed();
  return result.data;
}
export async function createChatTurn(
  client: ApiClient,
  input: ChatTurnInput,
  key: string,
  signal?: AbortSignal,
) {
  return parse(
    chatTurnResponseSchema,
    await client.request(`${base}/turns`, {
      method: "POST",
      body: input,
      idempotencyKey: key,
      signal,
    }),
  );
}
export async function getChatTurn(
  client: ApiClient,
  id: string,
  signal?: AbortSignal,
) {
  return parse(
    chatTurnResponseSchema,
    await client.request(`${base}/turns/${encodeURIComponent(id)}`, { signal }),
  );
}
export async function cancelChatTurn(
  client: ApiClient,
  id: string,
  signal?: AbortSignal,
) {
  return parse(
    chatTurnResponseSchema,
    await client.request(`${base}/turns/${encodeURIComponent(id)}/cancel`, {
      method: "POST",
      signal,
    }),
  );
}
export async function getChatPlan(
  client: ApiClient,
  id: string,
  signal?: AbortSignal,
) {
  return parse(
    publicChatPlanSchema,
    await client.request(`${base}/plans/${encodeURIComponent(id)}`, { signal }),
  );
}
export async function reviseChatPlan(
  client: ApiClient,
  id: string,
  actions: ChatAction[],
  signal?: AbortSignal,
) {
  return parse(
    publicChatPlanSchema,
    await client.request(`${base}/plans/${encodeURIComponent(id)}/revisions`, {
      method: "POST",
      body: { actions },
      signal,
    }),
  );
}

export async function applyChatPlan(
  client: ApiClient,
  projectId: string,
  input: ApplyChatPlanInput,
  idempotencyKey: string,
  signal?: AbortSignal,
): Promise<ApplyChatPlanResult> {
  const { data } = await client.requestEnvelope<ApplyChatPlanResult>(
    `${WORK_ROOT}/projects/${encodeURIComponent(projectId)}/chat-plans/apply/`,
    {
      method: "POST",
      body: input,
      idempotencyKey,
      signal,
    },
  );
  return parse(applyChatPlanResultSchema, data);
}

export async function getChatPlanReceipt(
  client: ApiClient,
  projectId: string,
  planId: string,
  signal?: AbortSignal,
): Promise<ApplyChatPlanResult> {
  const { data } = await client.requestEnvelope<ApplyChatPlanResult>(
    `${WORK_ROOT}/projects/${encodeURIComponent(projectId)}/chat-plans/${encodeURIComponent(planId)}/receipt/`,
    { signal },
  );
  return parse(applyChatPlanResultSchema, data);
}

const streamErrorSchema = z
  .object({ code: z.string(), message: z.string() })
  .passthrough();
// A plan may contain 100 actions with large text fields; bound incomplete frames without truncating valid plans.
const maxEventCharacters = 32 * 1024 * 1024;

/** One connection only. The session layer owns reconnection/polling and project/session checks. */
export async function watchChatTurn(
  client: ApiClient,
  turnId: string,
  onTurn: (turn: ChatTurnResponse) => void,
  signal: AbortSignal,
): Promise<void> {
  signal.throwIfAborted();
  const response = await client.stream(
    `${base}/turns/${encodeURIComponent(turnId)}/events`,
    { signal },
  );
  if (
    !response.headers
      .get("content-type")
      ?.toLowerCase()
      .startsWith("text/event-stream") ||
    !response.body
  ) {
    await response.body?.cancel();
    throw malformed();
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  let event = "";
  let data: string[] = [];
  let eventSize = 0;
  function dispatch() {
    if (data.length && (event === "status" || event === "error")) {
      let payload: unknown;
      try {
        payload = JSON.parse(data.join("\n"));
      } catch {
        throw malformed();
      }
      if (event === "error") {
        const error = parse(streamErrorSchema, payload);
        const metadata = parseApiErrorMetadata(error);
        throw new ApiError({
          ...metadata,
          requestId: response.headers.get("x-request-id") ?? metadata.requestId,
          retryAfterSeconds: parseRetryAfter(response) ?? metadata.retryAfterSeconds,
          status:
            typeof error.status_code === "number" &&
            Number.isInteger(error.status_code) &&
            error.status_code >= 400 &&
            error.status_code <= 599
              ? error.status_code
              : error.code === "AUTHENTICATION_REQUIRED"
                ? 401
                : error.code === "TARGET_ACCESS_DENIED"
                  ? 403
                  : error.code === "CHAT_TURN_NOT_FOUND"
                    ? 404
                    : 0,
          code: error.code,
          message: error.message,
        });
      }
      const turn = parse(chatTurnResponseSchema, payload);
      if (turn.turn_id !== turnId) throw malformed();
      signal.throwIfAborted();
      onTurn(turn);
    }
    data = [];
    event = "";
    eventSize = 0;
  }
  function line(value: string) {
    eventSize += value.length;
    if (eventSize > maxEventCharacters) throw malformed();
    if (!value) {
      dispatch();
      return;
    }
    if (value.startsWith(":")) return;
    const colon = value.indexOf(":");
    const field = colon < 0 ? value : value.slice(0, colon);
    const content = colon < 0 ? "" : value.slice(colon + 1).replace(/^ /, "");
    if (field === "event") event = content;
    if (field === "data") data.push(content);
  }
  const abort = () => {
    void reader.cancel().catch(() => undefined);
  };
  signal.addEventListener("abort", abort, { once: true });
  try {
    signal.throwIfAborted();
    while (true) {
      const chunk = await reader.read();
      signal.throwIfAborted();
      pending += decoder.decode(chunk.value, { stream: !chunk.done });
      // Preserve CR at a chunk boundary to distinguish CRLF from two separate lines.
      let start = 0;
      for (let i = 0; i < pending.length; i++) {
        const character = pending[i];
        if (character !== "\n" && character !== "\r") continue;
        if (character === "\r" && i === pending.length - 1 && !chunk.done)
          break;
        line(pending.slice(start, i));
        if (character === "\r" && pending[i + 1] === "\n") i++;
        start = i + 1;
      }
      pending = pending.slice(start);
      if (pending.length + eventSize > maxEventCharacters) throw malformed();
      // Per SSE, an event without a final blank line is incomplete and is discarded at EOF.
      if (chunk.done) return;
    }
  } finally {
    signal.removeEventListener("abort", abort);
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}
