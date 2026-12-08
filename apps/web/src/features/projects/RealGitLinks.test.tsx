import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { LEADER_ID, MEMBER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildGroup, classroomHandlers } from "@/test/classroomHandlers";
import { leaderTestSession, renderAppRoutes } from "@/test/render";
import {
  buildDefaultStates,
  buildGitHubLink,
  buildProject,
  buildProjectMember,
  buildSprint,
  buildTask,
  workHandlers,
  type WorkCall,
  type WorkFixture,
} from "@/test/workHandlers";

function setup(fixture: Partial<WorkFixture>, services = "auth,classroom,work,integrations") {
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
  return { calls, ...renderAppRoutes("/projects/project-1/board?issue=NEXUS-1", leaderTestSession) };
}

const writes = (calls: WorkCall[]) => calls.filter((call) => call.method !== "GET");

describe("Real issue panel — GitHub links", () => {
  it("tells a pending candidate apart from a confirmed link", async () => {
    setup({
      githubLinks: {
        t1: [
          buildGitHubLink(),
          buildGitHubLink({ id: "link-2", link_type: "COMMIT", github_ref_id: "9a4d8c2", github_title: "NEXUS-1 form", confirmation_status: "PENDING", github_url: "https://github.com/nhom-nexus/nexus/commit/9a4d8c2" }),
        ],
      },
    });
    const list = await screen.findByRole("list", { name: "Liên kết GitHub" }, { timeout: 5000 });
    const [confirmed, pending] = within(list).getAllByRole("listitem");
    expect(within(confirmed).getByText("Đã xác nhận")).toBeInTheDocument();
    expect(within(confirmed).queryByRole("button", { name: /Xác nhận/ })).not.toBeInTheDocument();
    expect(within(pending).getByText("Chờ xác nhận")).toBeInTheDocument();
    expect(within(pending).getByRole("button", { name: "Xác nhận liên kết NEXUS-1 form" })).toBeInTheDocument();
  });

  it("confirms a pending link with an idempotency key, then shows it as confirmed", async () => {
    const user = userEvent.setup();
    const { calls } = setup({ githubLinks: { t1: [buildGitHubLink({ confirmation_status: "PENDING" })] } });
    await user.click(await screen.findByRole("button", { name: "Xác nhận liên kết Đăng nhập" }, { timeout: 5000 }));
    await waitFor(() => expect(writes(calls)).toHaveLength(1));
    expect(writes(calls)[0]).toMatchObject({ method: "POST", path: "/tasks/t1/github-links/link-1/confirm/" });
    expect(writes(calls)[0].idempotencyKey).toBeTruthy();
    expect(await screen.findByText("Đã xác nhận")).toBeInTheDocument();
  });

  it("removes a link after confirmation", async () => {
    const user = userEvent.setup();
    const { calls } = setup({ githubLinks: { t1: [buildGitHubLink()] } });
    await user.click(await screen.findByRole("button", { name: "Gỡ liên kết Đăng nhập" }, { timeout: 5000 }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Gỡ liên kết" }));
    await waitFor(() => expect(writes(calls).map((call) => call.method)).toEqual(["DELETE"]));
    expect(await screen.findByText("Chưa có liên kết mã nguồn.")).toBeInTheDocument();
  });

  it("shows the server's reason when the link cannot be confirmed", async () => {
    const user = userEvent.setup();
    setup({
      githubLinks: { t1: [buildGitHubLink({ confirmation_status: "PENDING", is_verified: false })] },
      linkWriteError: { status: 422, code: "VALIDATION_ERROR", message: "Người liên kết chưa xác minh tài khoản GitHub." },
    });
    await user.click(await screen.findByRole("button", { name: "Xác nhận liên kết Đăng nhập" }, { timeout: 5000 }));
    expect(await screen.findByText("Người liên kết chưa xác minh tài khoản GitHub.")).toBeInTheDocument();
  });

  it("keeps the summary links and requests no link list when integrations is off", async () => {
    const { calls } = setup({ githubLinks: { t1: [buildGitHubLink()] } }, "auth,classroom,work");
    await screen.findByText("Chưa có liên kết mã nguồn.", undefined, { timeout: 5000 });
    expect(calls.filter((call) => call.path.includes("github-links"))).toHaveLength(0);
    expect(screen.queryByRole("list", { name: "Liên kết GitHub" })).not.toBeInTheDocument();
  });

  it("shows links without confirm or remove buttons on an archived project", async () => {
    setup({
      projects: [buildProject({ id: "project-1", archived_at: "2026-11-01T00:00:00Z" })],
      githubLinks: { t1: [buildGitHubLink({ confirmation_status: "PENDING" }), buildGitHubLink({ id: "link-2", github_ref_id: "42" })] },
    });
    const list = await screen.findByRole("list", { name: "Liên kết GitHub" }, { timeout: 5000 });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(within(list).queryByRole("button")).not.toBeInTheDocument();
  });

  it("says the link no longer exists when removing it fails with not found", async () => {
    const user = userEvent.setup();
    setup({
      githubLinks: { t1: [buildGitHubLink()] },
      linkWriteError: { status: 404, code: "RESOURCE_NOT_FOUND", message: "link gone" },
    });
    await user.click(await screen.findByRole("button", { name: "Gỡ liên kết Đăng nhập" }, { timeout: 5000 }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Gỡ liên kết" }));
    expect(await screen.findByText(/Không tìm thấy mục cần dùng/)).toBeInTheDocument();
    expect(screen.queryByText("link gone")).not.toBeInTheDocument();
  });

  it("says the links could not be loaded when the list request fails", async () => {
    setup({ linksReadError: { status: 503, code: "SERVICE_UNAVAILABLE", message: "down" } });
    expect(await screen.findByText("Không tải được liên kết GitHub.", undefined, { timeout: 5000 })).toBeInTheDocument();
  });
});
