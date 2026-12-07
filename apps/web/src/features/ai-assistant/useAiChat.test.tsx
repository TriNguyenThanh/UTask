import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useAiChat } from "@/features/ai-assistant/hooks/useAiChat";

const auth = vi.hoisted(() => ({ userId: "user-1" as string | null }));
vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({ user: auth.userId ? { id: auth.userId } : null }),
}));

function wrapper({ children }: Readonly<{ children: ReactNode }>) {
  return <MemoryRouter>{children}</MemoryRouter>;
}

function setup() {
  return renderHook(() => useAiChat(), { wrapper });
}

/** Chạy hết độ trễ giả lập của adapter (tối đa 600 ms). */
async function settleAdapter() {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(700);
  });
}

function messageTexts(chat: ReturnType<typeof useAiChat>, index = 0) {
  return chat.conversations[index]?.messages.map((message) => message.text);
}

describe("useAiChat", () => {
  beforeEach(() => {
    auth.userId = "user-1";
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  });
  afterEach(() => vi.useRealTimers());

  it("refuses empty questions and a second question while one is waiting", async () => {
    const { result } = setup();

    expect(result.current.submit("   ")).toBe(false);
    expect(result.current.activeConversation.messages).toHaveLength(0);

    act(() => {
      expect(result.current.submit("Sprint là gì?")).toBe(true);
    });
    expect(result.current.isBusy).toBe(true);
    act(() => {
      expect(result.current.submit("Backlog là gì?")).toBe(false);
    });
    expect(messageTexts(result.current)).toEqual(["Sprint là gì?"]);

    await settleAdapter();
    expect(result.current.isBusy).toBe(false);
    expect(result.current.activeConversation.messages).toHaveLength(2);
  });

  it("keeps a late answer in its own conversation after the user switched away", async () => {
    const { result } = setup();
    act(() => {
      result.current.submit("Sprint là gì?");
    });
    const firstId = result.current.activeConversation.id;
    act(() => result.current.newConversation());
    expect(result.current.isBusy).toBe(false);

    await settleAdapter();

    expect(result.current.conversations.find((item) => item.id === firstId)?.messages).toHaveLength(2);
    expect(result.current.activeConversation.messages).toHaveLength(0);
    expect(result.current.announcement).toBe("");
  });

  it("deleting a conversation cancels its request so no answer is written anywhere", async () => {
    const { result } = setup();
    act(() => {
      result.current.submit("Sprint là gì?");
    });
    act(() => result.current.deleteConversation(result.current.activeConversation.id));

    await settleAdapter();

    expect(result.current.conversations).toHaveLength(1);
    expect(result.current.activeConversation.messages).toHaveLength(0);
    expect(result.current.isBusy).toBe(false);
  });

  it("drops conversations, draft and in-flight answers when the account changes", async () => {
    const { result, rerender } = setup();
    act(() => {
      result.current.submit("Sprint là gì?");
      result.current.setDraft("câu đang gõ dở");
    });

    auth.userId = "user-2";
    rerender();
    await settleAdapter();

    expect(result.current.conversations).toHaveLength(1);
    expect(result.current.activeConversation.messages).toHaveLength(0);
    expect(result.current.draft).toBe("");
    expect(result.current.isBusy).toBe(false);
  });

  it("fails the first attempt of the error scenario and succeeds when retried", async () => {
    const { result } = setup();
    act(() => {
      result.current.submit("thử lỗi");
    });
    await settleAdapter();

    const failure = result.current.activeConversation.messages.find((message) => message.kind === "error");
    expect(failure).toBeDefined();
    expect(result.current.announcement).toContain("Thử lại");

    act(() => {
      expect(result.current.retry(failure?.id ?? "")).toBe(true);
    });
    await settleAdapter();

    const { messages } = result.current.activeConversation;
    expect(messages.filter((message) => message.role === "user")).toHaveLength(1);
    expect(messages.some((message) => message.kind === "error")).toBe(false);
    expect(messages.at(-1)?.role).toBe("assistant");
  });
});
