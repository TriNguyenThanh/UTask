import { describe, expect, it } from "vitest";

import {
  aiChatReducer,
  createInitialChatState,
  settleReply,
  type AiRequestTicket,
} from "@/features/ai-assistant/hooks/useAiChat";
import type { MockChatReply } from "@/features/ai-assistant/mocks/mockChatAdapter";
import type { ReadyResolution } from "@/features/ai-assistant/navigation/resolver";
import type { AiChatState, AiConversation, AiMessage } from "@/features/ai-assistant/types";

function conversation(id: string, messages: AiMessage[] = []): AiConversation {
  return { id, title: "Hội thoại mới", messages, createdAt: "2026-12-07T00:00:00.000Z" };
}

function userMessage(id: string, text: string): AiMessage {
  return { id, role: "user", kind: "text", text, at: "2026-12-07T00:00:00.000Z" };
}

function assistantText(id: string, text: string): AiMessage {
  return { id, role: "assistant", kind: "text", text, at: "2026-12-07T00:00:01.000Z" };
}

function twoConversations(): AiChatState {
  return {
    ...createInitialChatState("u1", conversation("a")),
    conversations: [conversation("a"), conversation("b")],
  };
}

function texts(state: AiChatState, id: string) {
  return state.conversations.find((item) => item.id === id)?.messages.map((message) => message.text);
}

describe("aiChatReducer request tickets", () => {
  it("writes a reply only for the live ticket of its conversation and clears pending", () => {
    let state = aiChatReducer(twoConversations(), {
      type: "begin",
      conversationId: "a",
      requestId: "r1",
      userMessage: userMessage("m1", "Sprint là gì?"),
    });
    expect(state.pending).toEqual({ a: "r1" });

    state = aiChatReducer(state, { type: "reply", conversationId: "a", requestId: "r1", messages: [assistantText("m2", "Một chu kỳ.")] });

    expect(texts(state, "a")).toEqual(["Sprint là gì?", "Một chu kỳ."]);
    expect(state.pending).toEqual({});
  });

  it("drops the late reply of a superseded ticket", () => {
    let state = aiChatReducer(twoConversations(), { type: "begin", conversationId: "a", requestId: "old", userMessage: userMessage("m1", "một") });
    state = aiChatReducer(state, { type: "begin", conversationId: "a", requestId: "new", userMessage: userMessage("m2", "hai") });

    const afterLate = aiChatReducer(state, { type: "reply", conversationId: "a", requestId: "old", messages: [assistantText("x", "trả lời cũ")] });

    expect(afterLate).toBe(state);
    expect(state.pending).toEqual({ a: "new" });
  });

  it("keeps tickets of other conversations alive when switching or creating conversations", () => {
    let state = aiChatReducer(twoConversations(), { type: "begin", conversationId: "a", requestId: "r1", userMessage: userMessage("m1", "xin chào") });
    state = aiChatReducer(state, { type: "switchConversation", id: "b" });
    state = aiChatReducer(state, { type: "newConversation", conversation: conversation("c") });
    expect(state.pending).toEqual({ a: "r1" });

    state = aiChatReducer(state, { type: "reply", conversationId: "a", requestId: "r1", messages: [assistantText("m2", "Chào bạn")] });

    // Trả lời nằm đúng hội thoại cũ, không chen vào hội thoại đang mở, và không đổi thông báo của hội thoại đang mở.
    expect(texts(state, "a")).toEqual(["xin chào", "Chào bạn"]);
    expect(texts(state, "c")).toEqual([]);
    expect(state.activeId).toBe("c");
    expect(state.announcement).toBe("");
  });

  it("shows busy only for the conversation that is waiting", () => {
    const state = aiChatReducer(twoConversations(), { type: "begin", conversationId: "a", requestId: "r1", userMessage: userMessage("m1", "xin chào") });
    expect(state.pending.a).toBe("r1");
    expect(aiChatReducer(state, { type: "switchConversation", id: "b" }).pending.b).toBeUndefined();
  });

  it("ignores replies for a conversation that was deleted, and clears its pending ticket", () => {
    let state = aiChatReducer(twoConversations(), { type: "begin", conversationId: "b", requestId: "r1", userMessage: userMessage("m1", "xin chào") });
    state = aiChatReducer(state, { type: "deleteConversation", id: "b", replacement: conversation("z") });
    expect(state.pending).toEqual({});

    const afterLate = aiChatReducer(state, { type: "reply", conversationId: "b", requestId: "r1", messages: [assistantText("m2", "muộn")] });

    expect(afterLate).toBe(state);
    expect(state.conversations.map((item) => item.id)).toEqual(["a"]);
  });

  it("falls back to the replacement conversation when the last one is deleted", () => {
    const state = aiChatReducer(createInitialChatState("u1", conversation("a")), {
      type: "deleteConversation",
      id: "a",
      replacement: conversation("z"),
    });
    expect(state.conversations.map((item) => item.id)).toEqual(["z"]);
    expect(state.activeId).toBe("z");
  });

  it("retry removes the failed answer and re-asks without repeating the question", () => {
    let state = aiChatReducer(twoConversations(), { type: "begin", conversationId: "a", requestId: "r1", userMessage: userMessage("m1", "thử lỗi") });
    state = aiChatReducer(state, {
      type: "fail",
      conversationId: "a",
      requestId: "r1",
      message: { id: "e1", role: "assistant", kind: "error", text: "Chưa trả lời được", retryOf: "m1", at: "2026-12-07T00:00:02.000Z" },
    });
    expect(texts(state, "a")).toEqual(["thử lỗi", "Chưa trả lời được"]);

    state = aiChatReducer(state, { type: "begin", conversationId: "a", requestId: "r2", removeMessageId: "e1" });

    expect(texts(state, "a")).toEqual(["thử lỗi"]);
    expect(state.pending).toEqual({ a: "r2" });
  });

  it("titles a conversation after its first question and keeps the title afterwards", () => {
    let state = aiChatReducer(twoConversations(), {
      type: "begin",
      conversationId: "a",
      requestId: "r1",
      userMessage: userMessage("m1", "Sprint là gì và vì sao nhóm chúng ta cần chia công việc theo sprint?"),
    });
    const title = state.conversations[0].title;
    expect(title.length).toBeLessThanOrEqual(40);
    expect(title.endsWith("…")).toBe(true);

    state = aiChatReducer(state, { type: "reply", conversationId: "a", requestId: "r1", messages: [assistantText("m2", "ok")] });
    state = aiChatReducer(state, { type: "begin", conversationId: "a", requestId: "r2", userMessage: userMessage("m3", "câu khác") });
    expect(state.conversations[0].title).toBe(title);
  });

  it("announces the waiting state again when the user switches into, or falls back to, a conversation still waiting", () => {
    let state = aiChatReducer(twoConversations(), { type: "begin", conversationId: "a", requestId: "r1", userMessage: userMessage("m1", "xin chào") });
    state = aiChatReducer(state, { type: "switchConversation", id: "b" });
    expect(state.announcement).toBe("");

    state = aiChatReducer(state, { type: "switchConversation", id: "a" });
    expect(state.announcement).toBe("Trợ lý đang soạn câu trả lời.");

    state = aiChatReducer(state, { type: "switchConversation", id: "b" });
    state = aiChatReducer(state, { type: "deleteConversation", id: "b", replacement: conversation("z") });
    expect(state.activeId).toBe("a");
    expect(state.announcement).toBe("Trợ lý đang soạn câu trả lời.");
  });
});

describe("aiChatReducer append", () => {
  it("writes to the conversation being read, keeps pending untouched and announces the text", () => {
    let state = aiChatReducer(twoConversations(), { type: "begin", conversationId: "b", requestId: "r1", userMessage: userMessage("m1", "xin chào") });
    state = aiChatReducer(state, { type: "append", messages: [assistantText("m2", "Đang mở Bàn làm việc.")] });

    expect(texts(state, "a")).toEqual(["Đang mở Bàn làm việc."]);
    expect(texts(state, "b")).toEqual(["xin chào"]);
    expect(state.pending).toEqual({ b: "r1" });
    expect(state.announcement).toBe("Trợ lý: Đang mở Bàn làm việc.");
  });

  it("reads out the choices of a selection message so screen reader users hear what they can pick", () => {
    const choice: AiMessage = {
      id: "m1",
      role: "assistant",
      kind: "choice",
      text: "Có 2 dự án trùng tên. Bạn chọn giúp mình:",
      options: [
        { label: "Thư viện (LIBA)", intent: { destinationId: "projectBoard", rawParams: { projectId: "a" } } },
        { label: "Thư viện (LIBB)", intent: { destinationId: "projectBoard", rawParams: { projectId: "b" } } },
      ],
      at: "2026-12-07T00:00:00.000Z",
    };
    const state = aiChatReducer(twoConversations(), { type: "append", messages: [choice] });

    expect(state.announcement).toBe("Trợ lý: Có 2 dự án trùng tên. Bạn chọn giúp mình: Thư viện (LIBA), Thư viện (LIBB)");
  });
});

describe("settleReply", () => {
  const target: ReadyResolution = {
    status: "ready",
    destinationId: "projectBoard",
    label: "Bảng công việc",
    displayLabel: "Bảng công việc dự án Thư viện",
    path: "/projects/p-1/board",
    pinned: { projectId: "p-1" },
  };
  const intent = { destinationId: "projectBoard", rawParams: {} } as const;
  const project = { pageType: "project", projectId: "p-1", displayLabel: "Dự án Thư viện" } as const;
  const ticket: AiRequestTicket = {
    requestId: "r1",
    conversationId: "a",
    userId: "u1",
    context: project,
    controller: new AbortController(),
  };
  const command: MockChatReply = { kind: "command", intent, target };

  it("opens the page only when the chat is open, in the conversation being read, on the page it was asked from", () => {
    const result = settleReply(command, ticket, { isChatOpen: true, activeId: "a", context: project });
    expect(result.open).toBe(target);
    expect(result.messages[0].text).toBe("Đang mở Bảng công việc dự án Thư viện.");
  });

  it("leaves a card that remembers the verified project when the chat is closed or another conversation is open", () => {
    for (const view of [
      { isChatOpen: false, activeId: "a", context: project },
      { isChatOpen: true, activeId: "b", context: project },
    ]) {
      const result = settleReply(command, ticket, view);
      expect(result.open).toBeUndefined();
      expect(result.messages[0]).toMatchObject({ kind: "navigation", intent: { rawParams: { projectId: "p-1" } } });
    }
  });

  it("does not open the old target after the user moved to another project or page", () => {
    for (const moved of [
      { pageType: "project", projectId: "p-2", displayLabel: "Dự án Cửa hàng" },
      { pageType: "myWork", displayLabel: "Bàn làm việc" },
    ] as const) {
      const result = settleReply(command, ticket, { isChatOpen: true, activeId: "a", context: moved });
      expect(result.open).toBeUndefined();
      expect(result.messages[0].text).toContain(moved.displayLabel);
    }
  });

  it("passes plain answers through untouched", () => {
    const messages = [assistantText("m1", "Xin chào")];
    expect(settleReply({ kind: "messages", messages }, ticket, { isChatOpen: false, activeId: "z", context: project })).toEqual({ messages });
  });
});
