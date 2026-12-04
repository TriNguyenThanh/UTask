import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LEADER_ID, MEMBER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildGroup, classroomHandlers } from "@/test/classroomHandlers";
import { leaderTestSession, memberTestSession, renderAppRoutes } from "@/test/render";
import {
  buildDefaultStates,
  buildEpic,
  buildLabel,
  buildProject,
  buildProjectMember,
  buildSprint,
  buildTask,
  workHandlers,
  type WorkCall,
  type WorkFixture,
} from "@/test/workHandlers";

function setup(
  path: string,
  fixture: Partial<WorkFixture>,
  session: typeof leaderTestSession | typeof memberTestSession = leaderTestSession,
) {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom,work");
  const calls: WorkCall[] = [];
  const full = {
    projects: [buildProject({ id: "project-1" })],
    members: {
      "project-1": [
        buildProjectMember({ user_id: LEADER_ID, role: "LEADER", display_name: "Nguyễn Hoàng Nam" }),
        buildProjectMember({ id: "pm-2", user_id: MEMBER_ID, role: "MEMBER", display_name: "Đặng Thảo Linh" }),
      ],
    },
    states: buildDefaultStates(),
    userNames: { [LEADER_ID]: "Nguyễn Hoàng Nam", [MEMBER_ID]: "Đặng Thảo Linh" },
    epics: [buildEpic({ id: "e1", name: "Xác thực", lead_user_id: MEMBER_ID })],
    labels: [buildLabel({ id: "l1", name: "frontend" })],
    sprints: [buildSprint({ id: "s1", name: "Sprint 1" })],
    sprintTasks: { s1: ["t1", "t2"] },
    tasks: [
      buildTask({ id: "t1", code: "NEXUS-1", title: "Thiết kế đăng nhập", state_id: "state-todo", version: 2, assignee_ids: [MEMBER_ID] }),
      buildTask({ id: "t2", code: "NEXUS-2", title: "API đăng nhập", state_id: "state-doing", sort_order: 2000 }),
    ],
    ...fixture,
    calls,
  } satisfies Partial<WorkFixture> & { projects: unknown[] };
  server.use(
    ...workHandlers(full as WorkFixture),
    ...classroomHandlers({
      classes: [buildClass({ id: "class-1" })],
      courses: [buildCourse({ id: "course-1" })],
      groups: { "class-1": [buildGroup({ id: "group-1", class_section: "class-1" })] },
    }),
    ...createAuthHandlers("default", createMemoryRepository("default")),
  );
  return { calls, fixture: full, ...renderAppRoutes(path, session) };
}

describe("Project settings access in real mode", () => {
  it("shows Forbidden to a member opening settings by URL", async () => {
    setup("/projects/project-1/settings", {}, memberTestSession);
    expect(await screen.findByRole("heading", { name: "Không đủ quyền truy cập" }, { timeout: 5000 })).toBeInTheDocument();
  });

  it("lets the leader reach settings", async () => {
    setup("/projects/project-1/settings", {});
    await screen.findByRole("heading", { level: 1 }, { timeout: 5000 });
    expect(screen.queryByRole("heading", { name: "Không đủ quyền truy cập" })).not.toBeInTheDocument();
  });
});
