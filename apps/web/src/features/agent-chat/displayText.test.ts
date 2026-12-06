import { describe, expect, it } from "vitest";
import { EMPTY_CHAT_ENTITY_LABELS, type ChatEntityLabels } from "./types";
import {
  lookupAnyEntityLabel,
  resolveEntityLabel,
  sanitizeAgentText,
  sanitizeVisualizations,
} from "./displayText";

const STATE_ID = "aaaaaaaa-0000-4000-8000-000000000001";
const SPRINT_ID = "33333333-3333-4333-8333-333333333333";
const TASK_ID = "bbbbbbbb-1111-4111-8111-111111111111";
const MEMBER_ID = "77777777-2222-4222-8222-222222222222";
const UNKNOWN_ID = "99999999-4444-4444-8444-444444444444";

const LABELS: ChatEntityLabels = {
  states: { [STATE_ID]: "Chờ xử lý" },
  sprints: { [SPRINT_ID]: "Sprint 1" },
  tasks: { [TASK_ID]: "Họp giao ban" },
  members: { [MEMBER_ID]: "Nguyễn An" },
};

describe("displayText", () => {
  it("resolves known IDs and replaces unresolved UUIDs without truncated hex fragments", () => {
    expect(resolveEntityLabel("states", STATE_ID, LABELS)).toBe("Chờ xử lý");
    expect(resolveEntityLabel("states", UNKNOWN_ID, LABELS)).toBe("Trạng thái đã chọn");
    expect(resolveEntityLabel("sprints", UNKNOWN_ID, LABELS)).toBe("Chu kỳ đã chọn");
    expect(resolveEntityLabel("tasks", "Công việc #bbbbbbbb", EMPTY_CHAT_ENTITY_LABELS)).toBe(
      "Công việc đã chọn",
    );
    expect(lookupAnyEntityLabel(MEMBER_ID, LABELS)).toBe("Nguyễn An");
  });

  it("sanitizes UUIDs, tagged IDs, and parenthesized IDs in agent prose while preserving human keys", () => {
    const raw = `Nguyễn An (${MEMBER_ID}) phụ trách UTASK-12 (${TASK_ID}) ở ${STATE_ID} trong Sprint 1 (${SPRINT_ID}), mã lạ id: ${UNKNOWN_ID} và Trạng thái #${UNKNOWN_ID.slice(0, 8)}.`;
    const result = sanitizeAgentText(raw, LABELS);

    expect(result).toContain("Nguyễn An phụ trách UTASK-12 (Họp giao ban) ở Chờ xử lý trong Sprint 1");
    expect(result).toContain("đối tượng liên quan");
    expect(result).toContain("Trạng thái đã chọn");
    expect(result).not.toContain(MEMBER_ID);
    expect(result).not.toContain(TASK_ID);
    expect(result).not.toContain(STATE_ID);
    expect(result).not.toContain(SPRINT_ID);
    expect(result).not.toContain(UNKNOWN_ID);
    expect(result).not.toContain(`#${UNKNOWN_ID.slice(0, 8)}`);

    const formatted = sanitizeAgentText(
      `Danh sách:\n  - Nguyễn An (${MEMBER_ID}).\n  - Gán cho (${UNKNOWN_ID}).`,
      LABELS,
    );
    expect(formatted).toBe("Danh sách:\n  - Nguyễn An.\n  - Gán cho.");
  });

  it("sanitizes visualization titles, categories, series names, headers, and string cells", () => {
    const sanitized = sanitizeVisualizations(
      [
        {
          type: "kpi_grid",
          title: `Tổng quan ${SPRINT_ID}`,
          items: [{ label: `Việc của ${MEMBER_ID}`, value: 4, context_text: `Ở ${STATE_ID}` }],
        },
        {
          type: "chart",
          chart_kind: "bar",
          title: `Khối lượng ${SPRINT_ID}`,
          categories: [MEMBER_ID, UNKNOWN_ID],
          series: [{ name: `Trạng thái ${STATE_ID}`, values: [3, 1] }],
        },
        {
          type: "table",
          title: `Danh sách ${SPRINT_ID}`,
          columns: [{ key: "task", label: `Công việc (${TASK_ID})` }],
          rows: [{ task: `${TASK_ID} - ${UNKNOWN_ID}` }],
        },
      ],
      LABELS,
    );

    const serialized = JSON.stringify(sanitized);
    for (const forbidden of [STATE_ID, SPRINT_ID, TASK_ID, MEMBER_ID, UNKNOWN_ID]) {
      expect(serialized).not.toContain(forbidden);
    }
    expect(sanitized[0]).toMatchObject({ title: "Tổng quan Sprint 1" });
    expect(sanitized[1]).toMatchObject({ categories: ["Nguyễn An", "đối tượng liên quan"] });
    expect(sanitized[2]).toMatchObject({
      rows: [{ task: "Họp giao ban - đối tượng liên quan" }],
    });
  });
});
