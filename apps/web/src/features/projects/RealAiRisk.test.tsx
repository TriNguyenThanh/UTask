import { screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { LEADER_ID, MEMBER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { aiHandlers, buildAiRisk, type AiCall, type AiFixture } from "@/test/aiHandlers";
import { buildClass, buildCourse, buildGroup, classroomHandlers } from "@/test/classroomHandlers";
import { leaderTestSession, memberTestSession, renderAppRoutes } from "@/test/render";
import {
  buildDefaultStates,
  buildProject,
  buildProjectMember,
  buildSprint,
  workHandlers,
  type WorkCall,
} from "@/test/workHandlers";

function setup(
  ai: AiFixture,
  session: typeof leaderTestSession | typeof memberTestSession = leaderTestSession,
  path = "/projects/project-1/info",
  services = "auth,classroom,work,ai",
) {
  vi.stubEnv("VITE_REAL_SERVICES", services);
  const calls: WorkCall[] = [];
  const aiCalls: AiCall[] = [];
  server.use(
    ...aiHandlers({ ...ai, calls: aiCalls }),
    ...workHandlers({
      projects: [buildProject({ id: "project-1" })],
      members: {
        "project-1": [
          buildProjectMember({ user_id: LEADER_ID, role: "LEADER", display_name: "Nguyễn Hoàng Nam" }),
          buildProjectMember({ id: "pm-2", user_id: MEMBER_ID, role: "MEMBER", display_name: "Đặng Thảo Linh" }),
        ],
      },
      states: buildDefaultStates(),
      userNames: { [LEADER_ID]: "Nguyễn Hoàng Nam", [MEMBER_ID]: "Đặng Thảo Linh" },
      sprints: [buildSprint({ id: "s1", name: "Sprint 1", status: "ACTIVE" })],
      tasks: [],
      calls,
    }),
    ...classroomHandlers({
      classes: [buildClass({ id: "class-1" })],
      courses: [buildCourse({ id: "course-1" })],
      groups: { "class-1": [buildGroup({ id: "group-1", class_section: "class-1" })] },
    }),
    ...createAuthHandlers("default", createMemoryRepository("default")),
  );
  return { calls, aiCalls, ...renderAppRoutes(path, session) };
}

const RISKY: AiFixture = {
  risk: {
    overall_level: "high",
    limitations: ["Chưa có dữ liệu hoạt động GitHub."],
    risks: [
      buildAiRisk({
        code: "BLOCKED_TASKS",
        level: "high",
        title: "Nhiều việc đang bị chặn",
        reason: "Ba nhiệm vụ bị chặn hơn 5 ngày.",
        evidence: [
          { source_type: "task", source_id: "t-1", observed_at: "2026-10-20T00:00:00Z" },
          { source_type: "task", source_id: "t-2", observed_at: "2026-10-20T00:00:00Z" },
        ],
        suggested_actions: ["Họp gỡ vướng với người phụ trách"],
      }),
    ],
  },
};

async function analyze(user: UserEvent, openName = "AI phân tích rủi ro") {
  await user.click(await screen.findByRole("button", { name: openName }, { timeout: 5000 }));
  await user.click(await screen.findByRole("button", { name: "Phân tích" }));
}

describe("AI risk analysis", () => {
  it("shows the overall level, each risk with evidence and actions, and the limits of the analysis", async () => {
    const user = userEvent.setup();
    const { aiCalls, calls } = setup(RISKY);
    await analyze(user);

    expect(await screen.findByText("Nhiều việc đang bị chặn")).toBeInTheDocument();
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getAllByText("Rủi ro cao")).toHaveLength(2);
    expect(within(dialog).getByText("Ba nhiệm vụ bị chặn hơn 5 ngày.")).toBeInTheDocument();
    expect(within(dialog).getByText(/Căn cứ: nhiệm vụ \(/)).toBeInTheDocument();
    expect(within(dialog).getByText("Họp gỡ vướng với người phụ trách")).toBeInTheDocument();
    expect(within(dialog).getByText("Chưa có dữ liệu hoạt động GitHub.")).toBeInTheDocument();
    expect(aiCalls[0]).toMatchObject({
      method: "POST",
      idempotencyKey: expect.any(String),
      body: { intent: "risk_analysis", target: { type: "project", id: "project-1" }, input: {} },
    });
    expect(calls.filter((call) => call.method !== "GET")).toHaveLength(0);
  });

  it("is offered to a member too, because it only reads", async () => {
    const user = userEvent.setup();
    setup(RISKY, memberTestSession);
    await analyze(user);
    expect(await screen.findByText("Nhiều việc đang bị chặn")).toBeInTheDocument();
  });

  it("says so when the AI finds no risk", async () => {
    const user = userEvent.setup();
    setup({ risk: { overall_level: "none", risks: [], limitations: [] } });
    await analyze(user);

    expect(await screen.findByText("Chưa thấy rủi ro")).toBeInTheDocument();
    expect(screen.getByText("AI không nêu rủi ro cụ thể nào.")).toBeInTheDocument();
  });

  it("analyzes the active sprint from the backlog with a sprint target", async () => {
    const user = userEvent.setup();
    const { aiCalls } = setup(RISKY, leaderTestSession, "/projects/project-1/backlog");
    await user.click(await screen.findByRole("button", { name: "AI rủi ro sprint" }, { timeout: 5000 }));
    await user.click(await screen.findByRole("button", { name: "Phân tích" }));

    expect(await screen.findByText("Nhiều việc đang bị chặn")).toBeInTheDocument();
    expect(aiCalls[0].body).toMatchObject({ intent: "risk_analysis", target: { type: "sprint", id: "s1" } });
  });

  it("shows how long to wait when rate limited and does not retry by itself", async () => {
    const user = userEvent.setup();
    const { aiCalls } = setup({ failWith: { status: 429, code: "RATE_LIMITED", message: "x", retryAfter: "7" } });
    await analyze(user);

    expect(
      await screen.findByText("Bạn gửi yêu cầu AI quá nhanh hoặc còn yêu cầu chưa xong. Thử lại sau 7 giây."),
    ).toBeInTheDocument();
    expect(aiCalls).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Phân tích" })).toBeEnabled();
  });

  it("stops waiting without error and lets the user analyze again", async () => {
    const user = userEvent.setup();
    setup({ ...RISKY, mode: "async" });
    await analyze(user);

    await user.click(await screen.findByRole("button", { name: "Ngừng chờ" }));

    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Phân tích" })).toBeEnabled();
  });

  it("is hidden when Work is real but AI is mocked", async () => {
    setup(RISKY, leaderTestSession, "/projects/project-1/info", "auth,classroom,work");
    await screen.findByText("Thông tin dự án", {}, { timeout: 5000 });
    expect(screen.queryByRole("button", { name: "AI phân tích rủi ro" })).not.toBeInTheDocument();
  });
});
