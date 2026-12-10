import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ChatAction, PublicChatPlan } from "@/lib/api/chat/dto";
import { ApiError } from "@/lib/api/errors";
import { ChatPlanCard } from "./ChatPlanCard";
import { ChatSessionError } from "./chatSession";

const now = Date.parse("2026-12-05T00:00:00Z");
function plan(
  actions: ChatAction[] = [
    {
      action_id: "task",
      type: "create_task",
      fields: {
        title: "Viết tài liệu",
        priority: "HIGH",
        description_html: "<b>Nội dung</b>",
        assignee_ids: ["member"],
      },
    },
  ],
): PublicChatPlan {
  return {
    plan_id: "plan",
    project_id: "project",
    version: 1,
    digest: "a".repeat(64),
    actions,
    created_at: "2026-12-05T00:00:00Z",
    expires_at: "2026-12-05T01:00:00Z",
    snapshots: [],
  };
}
function setup(value = plan(), extra = {}) {
  const props = {
    messageId: "message",
    plan: value,
    onRevise: vi.fn().mockResolvedValue(undefined),
    onReload: vi.fn().mockResolvedValue(undefined),
    onApply: vi.fn().mockResolvedValue({
      plan_id: value.plan_id,
      project_id: value.project_id,
      version: value.version,
      digest: value.digest,
      applied_at: "2026-12-05T00:01:00Z",
      board_revision: 2,
      applied_count: 1,
      results: [
        {
          action_id: "task",
          type: "create_task" as const,
          resource_type: "task" as const,
          resource_id: "00000000-0000-4000-8000-000000000010",
          version: 1,
          task_code: "UTASK-1",
          title: "Viết tài liệu",
        },
      ],
    }),
    busy: false,
    disabled: false,
    now,
    ...extra,
  };
  return { ...render(<ChatPlanCard {...props} />), props };
}
describe("ChatPlanCard", () => {
  it.each(["revise", "reload", "apply"] as const)(
    "displays normalized session errors for %s", async (kind) => {
      const message = "Dữ liệu dự án đã thay đổi. Hãy tải lại đề xuất.";
      const handler = vi.fn().mockRejectedValue(new ChatSessionError(message));
      setup(plan(), { [kind === "revise" ? "onRevise" : kind === "reload" ? "onReload" : "onApply"]: handler });
      const user = userEvent.setup();
      if (kind === "revise") await user.type(screen.getByLabelText("Tiêu đề"), " thêm");
      await user.click(screen.getByRole("button", { name: kind === "revise" ? "Lưu sửa" : kind === "reload" ? "Tải lại" : "Áp dụng" }));
      expect(await screen.findByRole("alert")).toHaveTextContent(message);
    },
  );
  it.each(["", " ", "a".repeat(401), "Traceback: private diagnostics", "Exception: private diagnostics", "SELECT password FROM users", "Error: private diagnostics", "https://private.example", " at private.ts:2"])(
    "filters unsafe ApiError messages in the card: %j", async (message) => {
      setup(plan(), { onApply: vi.fn().mockRejectedValue(new ApiError({ status: 422, message })) });
      await userEvent.setup().click(screen.getByRole("button", { name: "Áp dụng" }));
      expect(await screen.findByRole("alert")).toHaveTextContent("Chưa áp dụng được kế hoạch. Bạn có thể thử lại.");
    },
  );
  it.each(["revise", "reload", "apply"] as const)(
    "displays filtered ApiError messages for %s", async (kind) => {
      const message = "Dữ liệu đọc quá lớn. Hãy thu gọn phạm vi yêu cầu.";
      const handler = vi.fn().mockRejectedValue(new ApiError({ status: 422, code: "CONTEXT_TOO_LARGE", message }));
      setup(plan(), { [kind === "revise" ? "onRevise" : kind === "reload" ? "onReload" : "onApply"]: handler });
      const user = userEvent.setup();
      if (kind === "revise") await user.type(screen.getByLabelText("Tiêu đề"), " thêm");
      await user.click(screen.getByRole("button", { name: kind === "revise" ? "Lưu sửa" : kind === "reload" ? "Tải lại" : "Áp dụng" }));
      expect(await screen.findByRole("alert")).toHaveTextContent(message);
      expect(screen.getByLabelText("Tiêu đề")).toBeEnabled();
      if (kind === "revise") expect(screen.getByLabelText("Tiêu đề")).toHaveValue("Viết tài liệu thêm");
    },
  );
  it.each(["revise", "reload", "apply"] as const)(
    "does not expose raw errors for %s", async (kind) => {
      const handler = vi.fn().mockRejectedValue(new Error("private diagnostics"));
      setup(plan(), { [kind === "revise" ? "onRevise" : kind === "reload" ? "onReload" : "onApply"]: handler });
      const user = userEvent.setup();
      if (kind === "revise") await user.type(screen.getByLabelText("Tiêu đề"), " thêm");
      await user.click(screen.getByRole("button", { name: kind === "revise" ? "Lưu sửa" : kind === "reload" ? "Tải lại" : "Áp dụng" }));
      expect(await screen.findByRole("alert")).not.toHaveTextContent("private diagnostics");
    },
  );
  it("saves edited titles while retaining untouched fields and the original plan", async () => {
    const { props } = setup();
    const user = userEvent.setup();
    await user.clear(screen.getByLabelText("Tiêu đề"));
    await user.type(screen.getByLabelText("Tiêu đề"), "Tài liệu API");
    expect(
      screen.getByText(/bản nháp cần được kiểm tra lại/),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Lưu sửa" }));
    await waitFor(() =>
      expect(props.onRevise).toHaveBeenCalledWith("message", props.plan, [
        {
          ...props.plan.actions[0],
          fields: {
            ...(
              props.plan.actions[0] as Extract<
                ChatAction,
                { type: "create_task" }
              >
            ).fields,
            title: "Tài liệu API",
          },
        },
      ]),
    );
    expect(
      (props.plan.actions[0] as Extract<ChatAction, { type: "create_task" }>)
        .fields.title,
    ).toBe("Viết tài liệu");
  });
  it("edits sprint names and comment content while keeping references and mentions", async () => {
    const value = plan([
      {
        action_id: "sprint",
        type: "create_sprint",
        fields: { name: "Chu kỳ", goal: "Mục tiêu", start_date: "2026-12-05" },
      },
      {
        action_id: "comment",
        type: "add_comment",
        target: { kind: "project", project_id: "project" },
        content_html: "Nội dung",
        mentioned_user_ids: ["member"],
      },
    ]);
    const { props } = setup(value);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Tên chu kỳ"), " tiếp theo");
    await user.type(screen.getByLabelText("Nội dung bình luận"), " cập nhật");
    await user.click(screen.getByRole("button", { name: "Lưu sửa" }));
    expect(props.onRevise).toHaveBeenCalledWith("message", value, [
      {
        ...value.actions[0],
        fields: {
          name: "Chu kỳ tiếp theo",
          goal: "Mục tiêu",
          start_date: "2026-12-05",
        },
      },
      { ...value.actions[1], content_html: "Nội dung cập nhật" },
    ]);
  });
  it.each(["dependency", "reference"])(
    "protects %s actions from removal",
    (kind) => {
      setup(
        plan([
          {
            action_id: "first",
            type: "create_task",
            fields: { title: "Công việc" },
          },
          {
            action_id: "comment",
            type: "add_comment",
            target:
              kind === "reference"
                ? { action_id: "first" }
                : { kind: "project", project_id: "project" },
            depends_on: kind === "dependency" ? ["first"] : [],
            content_html: "Bình luận",
          },
        ]),
      );
      expect(
        screen.getByRole("button", { name: "Bỏ hành động 1" }),
      ).toBeDisabled();
      expect(
        screen.getByText(/hành động khác đang phụ thuộc/),
      ).toBeInTheDocument();
    },
  );
  it("allows removing an independent action only as an unsaved draft", async () => {
    const { props } = setup(
      plan([
        { action_id: "first", type: "create_task", fields: { title: "Một" } },
        { action_id: "second", type: "create_sprint", fields: { name: "Hai" } },
      ]),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Bỏ hành động 1" }),
    );
    expect(props.onRevise).not.toHaveBeenCalled();
    expect(
      screen.queryByRole("button", { name: "Bỏ hành động 1" }),
    ).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Hủy sửa" }));
    expect(screen.getByLabelText("Tiêu đề")).toHaveValue("Một");
  });
  it("renders untrusted preview and comment content as text", () => {
    const value = plan([
      {
        action_id: "comment",
        type: "add_comment",
        target: { kind: "project", project_id: "project" },
        content_html: '<img src=x onerror="alert(1)">',
      },
    ]);
    value.snapshots = [
      {
        action_id: "comment",
        before: {},
        after: { content_html: "<script>alert(1)</script>" },
      },
    ];
    const { container } = setup(value);
    expect(container.querySelector("img,script")).toBeNull();
    expect(screen.getByLabelText("Nội dung bình luận")).toHaveValue(
      '<img src=x onerror="alert(1)">',
    );
    expect(
      screen.getByText("<script>alert(1)</script>"),
    ).toBeInTheDocument();
  });
  it.each([{ disabled: true }, { busy: true }, { now: now + 3600001 }])(
    "locks editing for %j",
    (extra) => {
      setup(plan(), extra);
      expect(screen.getByLabelText("Tiêu đề")).toBeDisabled();
      expect(screen.getByRole("button", { name: "Lưu sửa" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "Áp dụng" })).toBeDisabled();
    },
  );
  it("keeps failed revisions editable and offers reload", async () => {
    const { props } = setup(plan(), {
      onRevise: vi.fn().mockRejectedValue(new Error("private diagnostics")),
    });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Tiêu đề"), " thêm");
    await user.click(screen.getByRole("button", { name: "Lưu sửa" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Chưa lưu được chỉnh sửa",
    );
    expect(screen.queryByText("private diagnostics")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Tiêu đề")).toHaveValue("Viết tài liệu thêm");
    await user.click(screen.getByRole("button", { name: "Tải lại" }));
    expect(props.onReload).toHaveBeenCalledWith("message", props.plan);
  });
  it("enables apply when clean and calls onApply, locking once applied", async () => {
    const { props, rerender } = setup();
    const user = userEvent.setup();
    const applyButton = screen.getByRole("button", { name: "Áp dụng" });
    expect(applyButton).toBeEnabled();

    await user.type(screen.getByLabelText("Tiêu đề"), " tạm");
    expect(screen.getByRole("button", { name: "Áp dụng" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Hủy sửa" }));
    expect(screen.getByRole("button", { name: "Áp dụng" })).toBeEnabled();

    await user.click(screen.getByRole("button", { name: "Áp dụng" }));
    expect(props.onApply).toHaveBeenCalledWith("message", props.plan);

    const receipt = await props.onApply.mock.results[0].value;
    rerender(<ChatPlanCard {...props} applied={receipt} />);
    expect(
      screen.getByText("Đã áp dụng 1 thao tác vào dự án."),
    ).toBeInTheDocument();
    expect(screen.getByText("UTASK-1 — Viết tài liệu")).toBeInTheDocument();
    expect(screen.getByLabelText("Tiêu đề")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Đã áp dụng" })).toBeDisabled();
  });

  it("renders compact creation preview without empty fields, raw HTML tags, or raw UUIDs", () => {
    const stateId = "aaaaaaaa-0000-4000-8000-000000000001";
    const sprintId = "33333333-3333-4333-8333-333333333333";
    const memberId = "77777777-7777-4777-8777-777777777777";
    const value = plan([
      {
        action_id: "create_meeting_task_1",
        type: "create_task",
        fields: {
          title: "Họp giao ban sprint 1",
          description_html: "<p>Tổ chức họp giao ban định kỳ cho Sprint 1.</p>",
          acceptance_criteria: "",
          type: "TASK",
          priority: "MEDIUM",
          story_points: 1,
          due_date: "2026-12-10",
          state_id: stateId,
          assignee_ids: [memberId],
          parent: null,
          sprint: { kind: "sprint", sprint_id: sprintId, version: 4 },
          scope_change_reason: "Bổ sung công việc họp giao ban theo yêu cầu.",
        },
      },
    ]);
    value.snapshots = [
      {
        action_id: "create_meeting_task_1",
        before: {},
        after: {
          title: "Họp giao ban sprint 1",
          description_html:
            "<p>Tổ chức họp giao ban định kỳ cho Sprint 1.</p><ul><li>Chốt tiến độ</li></ul>",
          acceptance_criteria: "",
          type: "TASK",
          priority: "MEDIUM",
          story_points: 1,
          due_date: "2026-12-10",
          state_id: stateId,
          assignee_ids: [memberId],
          parent: null,
          sprint: { kind: "sprint", sprint_id: sprintId, version: 4 },
          scope_change_reason: "Bổ sung công việc họp giao ban theo yêu cầu.",
        },
      },
    ];
    const { container } = setup(value, {
      entityLabels: {
        states: { [stateId]: "Chờ xử lý" },
        sprints: { [sprintId]: "Sprint 1" },
        tasks: {},
        members: { [memberId]: "Nam" },
      },
    });
    expect(container.querySelector("ul,li")).toBeNull();
    expect(screen.queryByText(/Trước:|Sau:|Chưa có/)).not.toBeInTheDocument();
    expect(screen.queryByText("Tiêu chí nghiệm thu")).not.toBeInTheDocument();
    expect(screen.queryByText("Công việc cha")).not.toBeInTheDocument();
    expect(screen.queryByText(stateId)).not.toBeInTheDocument();
    expect(screen.queryByText(sprintId)).not.toBeInTheDocument();
    expect(screen.getByText("Công việc")).toBeInTheDocument();
    expect(screen.getByText("Ưu tiên: Trung bình")).toBeInTheDocument();
    expect(screen.getByText("1 điểm")).toBeInTheDocument();
    expect(screen.getByText("Trạng thái: Chờ xử lý")).toBeInTheDocument();
    expect(screen.getByText("Hạn: 10/12/2026")).toBeInTheDocument();
    expect(screen.getByText("Sprint 1")).toBeInTheDocument();
    expect(screen.getByText("Nam")).toBeInTheDocument();
    expect(
      screen.getByText(/Tổ chức họp giao ban định kỳ cho Sprint 1\.\s*• Chốt tiến độ/),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Bổ sung công việc họp giao ban theo yêu cầu."),
    ).toBeInTheDocument();
  });

  it("formats unresolved UUIDs concisely and resolves local references and update diffs", () => {
    const unresolvedStateId = "bbbbbbbb-1111-4111-8111-111111111111";
    const taskId = "22222222-2222-4222-8222-222222222222";
    const oldSprintId = "33333333-3333-4333-8333-333333333333";
    const newSprintId = "44444444-4444-4444-8444-444444444444";
    const value = plan([
      {
        action_id: "new_sprint",
        type: "create_sprint",
        fields: { name: "Sprint 3" },
      },
      {
        action_id: "new_task",
        type: "create_task",
        depends_on: ["new_sprint"],
        fields: {
          title: "Việc theo sprint mới",
          state_id: unresolvedStateId,
          sprint: { action_id: "new_sprint" },
        },
      },
      {
        action_id: "move_task",
        type: "update_task",
        target: { kind: "task", task_id: taskId, version: 2 },
        fields: {
          sprint: { kind: "sprint", sprint_id: newSprintId, version: 1 },
          scope_change_reason: "Điều chỉnh kế hoạch",
        },
      },
    ]);
    value.snapshots = [
      {
        action_id: "new_task",
        before: {},
        after: {
          title: "Việc theo sprint mới",
          state_id: unresolvedStateId,
          sprint: { action_id: "new_sprint" },
        },
      },
      {
        action_id: "move_task",
        before: { sprint: oldSprintId, scope_change_reason: null },
        after: {
          sprint: { kind: "sprint", sprint_id: newSprintId, version: 1 },
          scope_change_reason: "Điều chỉnh kế hoạch",
        },
      },
    ];
    setup(value, {
      entityLabels: {
        states: {},
        sprints: { [oldSprintId]: "Sprint 1", [newSprintId]: "Sprint 2" },
        tasks: { [taskId]: "UTASK-1 — Xây dựng API" },
        members: {},
      },
    });
    expect(screen.queryByText(unresolvedStateId)).not.toBeInTheDocument();
    expect(screen.queryByText(/bbbbbbbb/i)).not.toBeInTheDocument();
    expect(screen.getByText("Trạng thái: Trạng thái đã chọn")).toBeInTheDocument();
    expect(screen.getByText("Chu kỳ mới: Sprint 3")).toBeInTheDocument();
    expect(screen.getByText("UTASK-1 — Xây dựng API")).toBeInTheDocument();
    expect(screen.getByText("Trước: Sprint 1")).toBeInTheDocument();
    expect(screen.getByText("Sau: Sprint 2")).toBeInTheDocument();
  });

  it("never leaks raw UUIDs from generic object refs or unknown scalar values", () => {
    const sprintId = "55555555-5555-4555-8555-555555555555";
    const unknownId = "66666666-6666-4666-8666-666666666666";
    const value = plan([
      {
        action_id: "upd_1",
        type: "update_task",
        target: { kind: "task", task_id: unknownId, version: 1 },
        fields: {
          title: `Cập nhật ${sprintId}`,
          sprint: { kind: "sprint", sprint_id: sprintId, version: 1 },
          scope_change_reason: "Bổ sung theo yêu cầu",
        },
      },
    ]);
    value.snapshots = [
      {
        action_id: "upd_1",
        before: {
          sprint: { sprint_id: unknownId },
          scope_change_reason: unknownId,
        },
        after: {
          sprint: { kind: "sprint", sprint_id: sprintId, version: 1 },
          scope_change_reason: "Bổ sung theo yêu cầu",
        },
      },
    ];
    setup(value, {
      entityLabels: {
        states: {},
        sprints: { [sprintId]: "Sprint 4" },
        tasks: {},
        members: {},
      },
    });
    expect(screen.queryByText(new RegExp(unknownId, "i"))).not.toBeInTheDocument();
    expect(screen.queryByText(/66666666/i)).not.toBeInTheDocument();
    expect(screen.getByText("Trước: Chu kỳ đã chọn")).toBeInTheDocument();
    expect(screen.getByText("Sau: Sprint 4")).toBeInTheDocument();
    expect(screen.getByText("Trước: Thông tin liên quan")).toBeInTheDocument();
  });

  it("hides apply action for non-leader members on leader-only plans", () => {
    setup(plan(), { canApplyLeaderActions: false });
    expect(
      screen.queryByRole("button", { name: "Áp dụng" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Chỉ trưởng nhóm mới có quyền áp dụng các thao tác quản lý trong kế hoạch này.",
      ),
    ).toBeInTheDocument();
  });

  it("keeps apply action for non-leader members on comment-only plans", async () => {
    const value = plan([
      {
        action_id: "comment_1",
        type: "add_comment",
        target: { kind: "project", project_id: "project" },
        content_html: "Cập nhật tiến độ",
      },
    ]);
    const { props } = setup(value, { canApplyLeaderActions: false });
    const applyButton = screen.getByRole("button", { name: "Áp dụng" });
    expect(applyButton).toBeEnabled();
    await userEvent.setup().click(applyButton);
    expect(props.onApply).toHaveBeenCalledWith("message", value);
  });

  it("hides apply action for read-only viewers", () => {
    setup(plan(), { onApply: undefined, canApplyLeaderActions: false });
    expect(
      screen.queryByRole("button", { name: "Áp dụng" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Chỉ trưởng nhóm mới có quyền áp dụng các thao tác quản lý trong kế hoạch này.",
      ),
    ).toBeInTheDocument();

    const commentPlan = plan([
      {
        action_id: "comment_readonly",
        type: "add_comment",
        target: { kind: "project", project_id: "project" },
        content_html: "Ghi chú",
      },
    ]);
    setup(commentPlan, { onApply: undefined, canApplyLeaderActions: true });
    expect(
      screen.getByText(
        "Bạn đang ở chế độ chỉ xem nên không thể áp dụng kế hoạch vào dự án.",
      ),
    ).toBeInTheDocument();
  });
});
