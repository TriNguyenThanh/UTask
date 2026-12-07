import { describe, expect, it } from "vitest";

import { aiChatReducer, createInitialChatState } from "@/features/ai-assistant/hooks/useAiChat";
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
