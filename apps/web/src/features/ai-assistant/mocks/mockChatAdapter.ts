import type { AiPageContext } from "@/features/ai-assistant/context/pageContext";
import { assistantText, choiceMessage, foundMessage, navigationCard } from "@/features/ai-assistant/lib/chatMessages";
import { normalizeVietnamese } from "@/features/ai-assistant/lib/normalizeVietnamese";
import {
  FAILURE_KEYWORD,
  FALLBACK_REPLY,
  NEGATION_REPLY,
  REPLY_RULES,
} from "@/features/ai-assistant/mocks/chatFixtures";
import { matchIntent } from "@/features/ai-assistant/navigation/intentMatcher";
import type { ReadyResolution, Resolution } from "@/features/ai-assistant/navigation/resolver";
import type { AiMessage, NavigationIntent } from "@/features/ai-assistant/types";

const MIN_LATENCY_MS = 200;
const MAX_LATENCY_MS = 600;

export interface MockChatOptions {
  /** Giải một ý định điều hướng. Chạy SAU độ trễ, nên thấy danh sách dự án/lớp vừa tải xong. */
  resolve: (intent: NavigationIntent) => Resolution;
  signal?: AbortSignal;
  /** Số lần đã thử lại câu này; kịch bản lỗi chỉ xảy ra ở lần gửi đầu (`0`). */
  attempt?: number;
}

/**
 * - `messages`: tin trả lời có thể ghi ngay.
 * - `command`: lệnh điều hướng rõ ràng đã `ready`. Có tự mở trang hay chỉ hiện thẻ do `useAiChat` quyết định, vì việc đó
 *   phụ thuộc chat còn mở, hội thoại còn đang xem và trang chưa đổi vào lúc kết quả về (kế hoạch mục 5.5, luật 5).
 */
export type MockChatReply =
  | { kind: "messages"; messages: AiMessage[] }
  | { kind: "command"; intent: NavigationIntent; target: ReadyResolution };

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
 * Trợ lý giả lập: trả lời theo kịch bản trong `chatFixtures`, chậm 200–600 ms như một cuộc gọi thật. Ý định điều hướng
 * luôn đi qua resolver (`options.resolve`) trước khi có thẻ hoặc lệnh. Bị hủy thì từ chối bằng chính lý do của
 * `AbortSignal` (một `AbortError`), không ghi gì.
 */
export async function sendMockChatMessage(
  input: string,
  context: AiPageContext | null,
  { resolve, signal, attempt = 0 }: MockChatOptions,
): Promise<MockChatReply> {
  const latency = MIN_LATENCY_MS + Math.floor(Math.random() * (MAX_LATENCY_MS - MIN_LATENCY_MS + 1));
  await wait(latency, signal);

  const normalized = normalizeVietnamese(input);
  if (attempt === 0 && normalized.includes(FAILURE_KEYWORD)) throw new MockChatFailure();

  const match = matchIntent(input);
  if (match.kind === "negated") return { kind: "messages", messages: [assistantText(NEGATION_REPLY)] };
  if (match.kind === "match") {
    const resolution = resolve(match.intent);
    if (resolution.status === "ready") {
      if (match.mode === "command") return { kind: "command", intent: match.intent, target: resolution };
      return { kind: "messages", messages: [navigationCard(foundMessage(resolution), resolution, match.intent)] };
    }
    if (resolution.status === "needs_selection") {
      return { kind: "messages", messages: [choiceMessage(resolution.message, resolution.options)] };
    }
    return { kind: "messages", messages: [assistantText(resolution.message)] };
  }

  const rule = REPLY_RULES.find((candidate) => candidate.keywords.some((keyword) => normalized.includes(keyword)));
  return { kind: "messages", messages: [assistantText(rule ? rule.reply(context) : FALLBACK_REPLY)] };
}
