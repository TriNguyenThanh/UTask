import type { AiPageContext } from "@/features/ai-assistant/context/pageContext";
import { normalizeVietnamese } from "@/features/ai-assistant/lib/normalizeVietnamese";
import { FAILURE_KEYWORD, FALLBACK_REPLY, REPLY_RULES } from "@/features/ai-assistant/mocks/chatFixtures";
import type { AiMessage } from "@/features/ai-assistant/types";

const MIN_LATENCY_MS = 200;
const MAX_LATENCY_MS = 600;

export interface MockChatOptions {
  signal?: AbortSignal;
  /** Số lần đã thử lại câu này; kịch bản lỗi chỉ xảy ra ở lần gửi đầu (`0`). */
  attempt?: number;
}

/** Lỗi do kịch bản lỗi giả lập ném ra, để phân biệt với lỗi bị hủy. */
export class MockChatFailure extends Error {
  constructor() {
    super("mock-chat-failure");
    this.name = "MockChatFailure";
  }
}

function wait(ms: number, signal: AbortSignal | undefined) {
  return new Promise<void>((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason);
      return;
    }
    const timer = window.setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    function onAbort() {
      window.clearTimeout(timer);
      reject(signal?.reason);
    }
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

/**
 * Trợ lý giả lập: trả lời theo kịch bản trong `chatFixtures`, chậm 200–600 ms như một cuộc gọi thật.
 * Bị hủy thì từ chối bằng chính lý do của `AbortSignal` (một `AbortError`), không ghi gì.
 */
export async function sendMockChatMessage(
  input: string,
  context: AiPageContext | null,
  { signal, attempt = 0 }: MockChatOptions = {},
): Promise<AiMessage[]> {
  const latency = MIN_LATENCY_MS + Math.floor(Math.random() * (MAX_LATENCY_MS - MIN_LATENCY_MS + 1));
  await wait(latency, signal);

  const normalized = normalizeVietnamese(input);
  if (attempt === 0 && normalized.includes(FAILURE_KEYWORD)) throw new MockChatFailure();

  const rule = REPLY_RULES.find((candidate) => candidate.keywords.some((keyword) => normalized.includes(keyword)));
  const text = rule ? rule.reply(context) : FALLBACK_REPLY;
  return [{ id: crypto.randomUUID(), role: "assistant", kind: "text", text, at: new Date().toISOString() }];
}
