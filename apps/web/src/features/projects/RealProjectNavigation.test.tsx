import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LEADER_ID, MEMBER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildGroup, classroomHandlers } from "@/test/classroomHandlers";
import { leaderTestSession, memberTestSession, renderAppRoutes } from "@/test/render";
import {
  buildDefaultStates,
  buildProject,
  buildProjectMember,
  buildSprint,
  buildTask,
  workHandlers,
  type WorkCall,
  type WorkFixture,
} from "@/test/workHandlers";

function setup(fixture: Partial<WorkFixture>, route: string, session: typeof leaderTestSession = leaderTestSession, services = "auth,classroom,work,integrations") {
  vi.stubEnv("VITE_REAL_SERVICES", services);
  const calls: WorkCall[] = [];
  server.use(
    ...workHandlers({
      projects: [buildProject({ id: "project-1" })],
      members: {
        "project-1": [
          buildProjectMember({ user_id: LEADER_ID, role: "LEADER", display_name: "Nguyễn Hoàng Nam" }),
          buildProjectMember({ id: "pm-2", user_id: MEMBER_ID, role: "MEMBER", display_name: "Đặng Thảo Linh" }),
        ],
      },
      states: buildDefaultStates(),
      sprints: [buildSprint({ id: "s1", name: "Sprint 1" })],
      tasks: [buildTask({ id: "t1", code: "NEXUS-1", title: "Thiết kế đăng nhập", state_id: "state-todo" })],
      sprintTasks: { s1: ["t1"] },
      ...fixture,
      calls,
    }),
    ...classroomHandlers({
      classes: [buildClass({ id: "class-1" })],
      courses: [buildCourse({ id: "course-1" })],
      groups: { "class-1": [buildGroup({ id: "group-1", class_section: "class-1" })] },
    }),
    ...createAuthHandlers("default", createMemoryRepository("default")),
  );
  return { calls, ...renderAppRoutes(route, session) };
}


const WAIT = { timeout: 5000 };

describe("Real project navigation", () => {
  it("gives the leader Code and Settings tabs when integrations is on", async () => {
    setup({}, "/projects/project-1/info");
    const nav = await screen.findByRole("navigation", { name: "Project navigation" }, WAIT);
    expect(nav).toHaveTextContent("Mã nguồn");
    expect(nav).toHaveTextContent("Cài đặt");
  });

  it("hides Settings from a member and Code when integrations is off", async () => {
    setup({}, "/projects/project-1/info", memberTestSession, "auth,classroom,work");
    const nav = await screen.findByRole("navigation", { name: "Project navigation" }, WAIT);
    expect(nav).not.toHaveTextContent("Cài đặt");
    expect(nav).not.toHaveTextContent("Mã nguồn");
  });

  it("opens an issue that is outside the active sprint in the Backlog instead of failing on the Board", async () => {
    const { router } = setup({ sprints: [buildSprint({ id: "s1", name: "Sprint 1" })], sprintTasks: { s1: [] } }, "/projects/project-1/board?issue=NEXUS-1");
    await waitFor(() => expect(router.state.location.pathname).toBe("/projects/project-1/backlog"), WAIT);
    expect(router.state.location.search).toBe("?issue=NEXUS-1");
  });
});
