import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getCourseDirectory, publishCourseDirectory, resetCourseDirectory } from "@/features/ai-assistant/data/courseDirectory";
import { getProjectDirectory, publishProjectDirectory, resetProjectDirectory } from "@/features/ai-assistant/data/projectDirectory";
import { useAiChat, type AiChatNavigation } from "@/features/ai-assistant/hooks/useAiChat";
import type { ReadyResolution } from "@/features/ai-assistant/navigation/resolver";

const auth = vi.hoisted(() => ({ userId: "user-1" as string | null }));
vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({ user: auth.userId ? { id: auth.userId } : null }),
}));

function wrapper({ children }: Readonly<{ children: ReactNode }>) {
  return <MemoryRouter>{children}</MemoryRouter>;
}

const navigation = vi.hoisted(() => ({
  resolve: vi.fn<AiChatNavigation["resolve"]>(),
  go: vi.fn<AiChatNavigation["go"]>(() => Promise.resolve()),
  isOpen: vi.fn<AiChatNavigation["isOpen"]>(() => true),
  retryFailedPage: vi.fn<AiChatNavigation["retryFailedPage"]>(() => false),
}));

function setup() {
  return renderHook(() => useAiChat(navigation), { wrapper });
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

const READY: ReadyResolution = {
  status: "ready",
  destinationId: "myWork",
  label: "Bàn làm việc",
  displayLabel: "Bàn làm việc",
  path: "/my-work",
  pinned: {},
};

describe("useAiChat", () => {
  beforeEach(() => {
    auth.userId = "user-1";
    navigation.resolve.mockReset();
    navigation.go.mockClear();
    navigation.isOpen.mockReturnValue(true);
    resetProjectDirectory();
    resetCourseDirectory();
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

  describe("navigation", () => {
    it("opens the page and says so when the answer arrives with the chat open on the same page", async () => {
      navigation.resolve.mockReturnValue(READY);
      const { result } = setup();
      act(() => {
        result.current.submit("mở my work");
      });
      await settleAdapter();

      expect(navigation.go).toHaveBeenCalledTimes(1);
      expect(navigation.go).toHaveBeenCalledWith(READY);
      expect(result.current.activeConversation.messages.at(-1)).toMatchObject({ kind: "text", text: "Đang mở Bàn làm việc." });
    });

    it("leaves a card and does not open when the chat was closed before the answer arrived", async () => {
      navigation.resolve.mockReturnValue(READY);
      const { result } = setup();
      act(() => {
        result.current.submit("mở my work");
      });
      navigation.isOpen.mockReturnValue(false);
      await settleAdapter();

      expect(navigation.go).not.toHaveBeenCalled();
      expect(result.current.activeConversation.messages.at(-1)).toMatchObject({ kind: "navigation" });
    });

    it("leaves a card in the conversation that asked when the user is reading another one", async () => {
      navigation.resolve.mockReturnValue(READY);
      const { result } = setup();
      act(() => {
        result.current.submit("mở my work");
      });
      const askedId = result.current.activeConversation.id;
      act(() => result.current.newConversation());
      await settleAdapter();

      expect(navigation.go).not.toHaveBeenCalled();
      expect(result.current.conversations.find((item) => item.id === askedId)?.messages.at(-1)).toMatchObject({ kind: "navigation" });
      expect(result.current.activeConversation.messages).toHaveLength(0);
    });

    it("never opens a page after the account changed in the meantime", async () => {
      navigation.resolve.mockReturnValue(READY);
      const { result, rerender } = setup();
      act(() => {
        result.current.submit("mở my work");
      });
      auth.userId = "user-2";
      rerender();
      await settleAdapter();

      expect(navigation.go).not.toHaveBeenCalled();
      expect(result.current.activeConversation.messages).toHaveLength(0);
    });

    it("clears the project and class lists of the previous account", () => {
      publishProjectDirectory({ status: "ready", entries: [{ projectId: "p-1", name: "Thư viện" }] });
      publishCourseDirectory({ status: "ready", entries: [{ courseId: "c-1", name: "Web", courseCode: "WEB", section: null }] });
      const { rerender } = setup();

      auth.userId = "user-2";
      rerender();

      expect(getProjectDirectory()).toEqual({ status: "loading", entries: [] });
      expect(getCourseDirectory()).toEqual({ status: "loading", entries: [] });
    });

    it("re-resolves a card when it is clicked and opens only if still allowed", () => {
      const { result } = setup();
      const intent = { destinationId: "myWork", rawParams: {} } as const;

      navigation.resolve.mockReturnValueOnce(READY);
      act(() => {
        expect(result.current.activate(intent).status).toBe("ready");
      });
      expect(navigation.go).toHaveBeenCalledWith(READY);
      expect(result.current.activeConversation.messages.at(-1)).toMatchObject({ text: "Đang mở Bàn làm việc." });

      navigation.go.mockClear();
      navigation.resolve.mockReturnValueOnce({ status: "forbidden", message: "Bạn không có quyền mở Bàn làm việc." });
      act(() => {
        expect(result.current.activate(intent).status).toBe("forbidden");
      });
      expect(navigation.go).not.toHaveBeenCalled();
      expect(result.current.activeConversation.messages.at(-1)).toMatchObject({ text: "Bạn không có quyền mở Bàn làm việc." });
    });

    it("adds a status line that is read out without being presented as the assistant's words", () => {
      const { result } = setup();
      act(() => result.current.notify("Đã mở trang nhưng chưa tìm thấy phần bạn cần."));

      expect(result.current.activeConversation.messages.at(-1)).toMatchObject({
        role: "system",
        kind: "status",
        text: "Đã mở trang nhưng chưa tìm thấy phần bạn cần.",
      });
      expect(result.current.announcement).toBe("Đã mở trang nhưng chưa tìm thấy phần bạn cần.");
    });

    describe("destination failure", () => {
      const failure = { pathname: "/projects/p-1/board", reason: "load_failed" } as const;
      const intent = { destinationId: "projectBoard", rawParams: { projectId: "p-1" } } as const;
      const lastMessage = (chat: ReturnType<typeof useAiChat>) => chat.activeConversation.messages.at(-1);

      it("allows one retry that reloads the failed page when the user is still on it", () => {
        navigation.retryFailedPage.mockReturnValueOnce(true);
        const { result } = setup();
        act(() => void result.current.reportNavigationFailure(failure, intent, false));
        const message = lastMessage(result.current);
        expect(message).toMatchObject({ kind: "navigationFailure", canRetry: true });

        act(() => result.current.retryNavigation(message?.id ?? ""));
        act(() => result.current.retryNavigation(message?.id ?? ""));

        expect(navigation.retryFailedPage).toHaveBeenCalledTimes(1);
        expect(navigation.retryFailedPage).toHaveBeenCalledWith("/projects/p-1/board", intent);
        expect(navigation.go).not.toHaveBeenCalled();
        expect(lastMessage(result.current)).toMatchObject({ kind: "navigationFailure", canRetry: false });
      });

      it("re-resolves and opens the page again, marking it as retried, when the user has left the failed page", () => {
        navigation.retryFailedPage.mockReturnValueOnce(false);
        navigation.resolve.mockReturnValueOnce({ ...READY, destinationId: "projectBoard", path: "/projects/p-1/board" });
        const { result } = setup();
        act(() => void result.current.reportNavigationFailure(failure, intent, false));

        act(() => result.current.retryNavigation(lastMessage(result.current)?.id ?? ""));

        expect(navigation.go).toHaveBeenCalledWith(expect.objectContaining({ path: "/projects/p-1/board" }), { retried: true });
      });

      it("offers no retry for a failure that already came from a retry", () => {
        const { result } = setup();
        act(() => void result.current.reportNavigationFailure(failure, intent, true));
        expect(lastMessage(result.current)).toMatchObject({ kind: "navigationFailure", canRetry: false });
      });
    });
  });
});
