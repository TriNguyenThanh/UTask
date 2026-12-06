import { beforeEach, expect, it } from "vitest";
import {
  clearAllChats,
  readChat,
  storedEntries,
  writeChat,
} from "./sessionStorage";
import type { ChatEntry } from "./types";
const projectId = "11111111-1111-4111-8111-111111111111";
const sessionId = "22222222-2222-4222-8222-222222222222";
beforeEach(clearAllChats);
it("restores clarification choices and safe source metadata without storing plan actions", () => {
  const entries: ChatEntry[] = [
    {
      id: "clarify",
      role: "assistant",
      text: "Chọn công việc",
      result: {
        kind: "clarification",
        message: "Chọn công việc",
        questions: [
          {
            question: "Công việc nào?",
            options: [{ label: "Viết tài liệu", value: "docs" }],
          },
        ],
      },
      sources: [
        {
          domain: "project",
          as_of: "2026-12-06T00:00:00Z",
          status: "available",
        },
      ],
    },
    {
      id: "plan",
      role: "assistant",
      text: "Đề xuất",
      result: {
        kind: "plan",
        message: "Đề xuất",
        plan: {
          plan_id: "33333333-3333-4333-8333-333333333333",
          project_id: projectId,
          version: 1,
          digest: "a".repeat(64),
          actions: [
            {
              type: "create_task",
              action_id: "task",
              fields: { title: "Private plan data" },
            },
          ],
          created_at: "2026-12-06T00:00:00Z",
          expires_at: "2026-12-06T01:00:00Z",
        },
      },
    },
  ];
  expect(
    writeChat({
      version: 1,
      userId: "user",
      projectId,
      sessionId,
      open: true,
      draft: "",
      target: null,
      activeTurnId: null,
      pending: null,
      entries: storedEntries(entries),
    }),
  ).toBe(true);
  const saved = readChat("user", projectId);
  expect(saved?.entries[0].questions?.[0].options?.[0].value).toBe("docs");
  expect(saved?.entries[0].sources?.[0].domain).toBe("project");
  expect(saved?.entries[1].planId).toBe("33333333-3333-4333-8333-333333333333");
  expect(JSON.stringify(saved)).not.toContain("Private plan data");
});

it("persists extended conversations and long messages up to the raised bounds", () => {
  const entries: ChatEntry[] = Array.from({ length: 80 }, (_, index) => ({
    id: `entry-${index}`,
    role: index % 2 === 0 ? "user" : "assistant",
    text: index === 79 ? "x".repeat(20000) : `Tin nhắn ${index}`,
  }));
  expect(
    writeChat({
      version: 1,
      userId: "user",
      projectId,
      sessionId,
      open: true,
      draft: "",
      target: null,
      activeTurnId: null,
      pending: {
        key: "pending-key",
        input: {
          project_id: projectId,
          session_id: sessionId,
          message: "y".repeat(20000),
          history: entries
            .slice(0, 60)
            .map(({ role, text }) => ({ role, content: text })),
        },
      },
      entries: storedEntries(entries),
    }),
  ).toBe(true);
  const saved = readChat("user", projectId);
  expect(saved?.entries).toHaveLength(80);
  expect(saved?.entries[79].text).toHaveLength(20000);
  expect(saved?.pending?.input.history).toHaveLength(60);
});
