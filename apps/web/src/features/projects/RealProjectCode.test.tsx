import { screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LEADER_ID, MEMBER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildGroup, classroomHandlers } from "@/test/classroomHandlers";
import { leaderTestSession, memberTestSession, renderAppRoutes } from "@/test/render";
import {
  buildDefaultStates,
  buildGitHubActivity,
  buildProject,
  buildProjectMember,
  workHandlers,
  type WorkFixture,
} from "@/test/workHandlers";

function setup(fixture: Partial<WorkFixture> = {}, services = "auth,classroom,work,integrations", session: typeof leaderTestSession = leaderTestSession) {
  vi.stubEnv("VITE_REAL_SERVICES", services);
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
      ...fixture,
    }),
    ...classroomHandlers({
      classes: [buildClass({ id: "class-1" })],
      courses: [buildCourse({ id: "course-1" })],
      groups: { "class-1": [buildGroup({ id: "group-1", class_section: "class-1" })] },
    }),
    ...createAuthHandlers("default", createMemoryRepository("default")),
  );
  return renderAppRoutes("/projects/project-1/code", session);
}

describe("Real Code tab — GitHub activity", () => {
  it("lists pull requests, branches, commits and issues with their states", async () => {
    setup({ activity: buildGitHubActivity() });
    const pulls = await screen.findByRole("region", { name: "Pull Request" }, { timeout: 5000 });
    expect(within(pulls).getByRole("link", { name: "Đăng nhập" })).toHaveAttribute("href", "https://github.com/nhom-nexus/nexus/pull/42");
    expect(within(pulls).getByText("Đang mở")).toBeInTheDocument();
    expect(within(pulls).getByText("Gắn với 2 công việc")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Nhánh" })).getByText("feature/login")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Commit" })).getByText("NEXUS-1 thêm form đăng nhập")).toBeInTheDocument();
    expect(screen.getByText("nhom-nexus/nexus")).toBeInTheDocument();
  });

  it("does not turn a non-http link from GitHub data into a clickable link", async () => {
    setup({ activity: buildGitHubActivity() });
    const issues = await screen.findByRole("region", { name: "Issue trên GitHub" }, { timeout: 5000 });
    expect(within(issues).getByText("Lỗi nút gửi")).toBeInTheDocument();
    expect(within(issues).queryByRole("link")).not.toBeInTheDocument();
  });

  it("invites the leader to connect a repository when none is connected", async () => {
    setup();
    expect(await screen.findByText("Dự án chưa kết nối repository GitHub", undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Mở cài đặt dự án" })).toHaveAttribute("href", "/projects/project-1/settings");
  });

  it("tells a member to ask the leader, with no settings link", async () => {
    setup({}, undefined, memberTestSession);
    expect(await screen.findByText(/Trưởng nhóm cần kết nối/, undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Mở cài đặt dự án" })).not.toBeInTheDocument();
  });

  it("shows a waiting message while the connection is pending", async () => {
    setup({ activity: buildGitHubActivity({ status: "PENDING", branches: [], commits: [], pull_requests: [], issues: [] }) });
    expect(await screen.findByText("Đang kết nối repository", undefined, { timeout: 5000 })).toBeInTheDocument();
  });

  it.each([
    ["PARTIAL", /Một phần dữ liệu GitHub chưa tải được/],
    ["STALE", /đã cũ/],
    ["REAUTH_REQUIRED", /kết nối lại tài khoản GitHub/],
  ] as const)("keeps the data and adds a notice for %s", async (status, notice) => {
    setup({ activity: buildGitHubActivity({ status }) });
    expect(await screen.findByText(notice, undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Đăng nhập" })).toBeInTheDocument();
  });

  it("shows an error with retry when the activity cannot be loaded", async () => {
    setup({ activityError: { status: 503, code: "SERVICE_UNAVAILABLE", message: "Dịch vụ tạm thời không khả dụng." } });
    expect(await screen.findByRole("button", { name: "Thử lại" }, { timeout: 5000 })).toBeInTheDocument();
  });

  it("keeps the unavailable notice when integrations is not enabled", async () => {
    setup({ activity: buildGitHubActivity() }, "auth,classroom,work");
    expect(await screen.findByText("Mã nguồn chưa khả dụng", undefined, { timeout: 5000 })).toBeInTheDocument();
  });
});
