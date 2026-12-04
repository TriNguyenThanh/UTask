import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { LEADER_ID, MEMBER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildGroup, classroomHandlers } from "@/test/classroomHandlers";
import {
  buildGitHubRepository,
  buildInstallation,
  buildLinkedAccount,
  integrationHandlers,
  type IntegrationCall,
  type IntegrationFixture,
} from "@/test/integrationHandlers";
import { leaderTestSession, renderAppRoutes } from "@/test/render";
import {
  buildDefaultStates,
  buildProject,
  buildProjectMember,
  buildRepository,
  workHandlers,
  type WorkCall,
  type WorkFixture,
} from "@/test/workHandlers";

const redirectToExternal = vi.hoisted(() => vi.fn());
vi.mock("@/lib/navigation/externalRedirect", () => ({ redirectToExternal }));

function setup(work: Partial<WorkFixture> = {}, integration: IntegrationFixture = {}) {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom,work,integrations");
  const calls: WorkCall[] = [];
  const integrationCalls: IntegrationCall[] = [];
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
      ...work,
      calls,
    }),
    ...integrationHandlers({
      account: buildLinkedAccount(),
      installations: [buildInstallation()],
      repositories: { "900": [buildGitHubRepository(), buildGitHubRepository({ repository_id: "5002", name: "api", full_name: "nhom-nexus/api", private: true })] },
      ...integration,
      calls: integrationCalls,
    }),
    ...classroomHandlers({
      classes: [buildClass({ id: "class-1" })],
      courses: [buildCourse({ id: "course-1" })],
      groups: { "class-1": [buildGroup({ id: "group-1", class_section: "class-1" })] },
    }),
    ...createAuthHandlers("default", createMemoryRepository("default")),
  );
  return { calls, integrationCalls, ...renderAppRoutes("/projects/project-1/settings", leaderTestSession) };
}

const writes = (calls: WorkCall[]) => calls.filter((call) => call.method !== "GET");

describe("Real project repository — settings", () => {
  it("shows the connected repository", async () => {
    setup({ repository: buildRepository({ status: "CONNECTED", github_repo_owner: "nhom-nexus", github_repo_name: "nexus", github_default_branch: "main", connection_generation: 1 }) });
    expect(await screen.findByText("nhom-nexus/nexus", undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText(/nhánh main/)).toBeInTheDocument();
  });

  it("picks a repository from Integration, sends the generation it saw, then follows the pending state to connected", async () => {
    const user = userEvent.setup();
    const { calls } = setup();
    await user.click(await screen.findByRole("button", { name: "Chọn repository" }, { timeout: 5000 }));
    await user.click(await screen.findByRole("button", { name: "Chọn nhom-nexus/nexus" }));
    await waitFor(() => expect(writes(calls)).toHaveLength(1));
    const [write] = writes(calls);
    expect(write.path).toBe("/projects/project-1/github/repository/");
    expect(write.body).toMatchObject({ github_repo_id: "5001", expected_connection_generation: 0 });
    expect(write.idempotencyKey).toBe(write.body?.operation_id);
    expect(await screen.findByText("nhom-nexus/nexus", undefined, { timeout: 8000 })).toBeInTheDocument();
    expect(await screen.findByText("Đã kết nối", undefined, { timeout: 8000 })).toBeInTheDocument();
  }, 20_000);

  it("loads further repositories with Tải thêm", async () => {
    const user = userEvent.setup();
    const { integrationCalls } = setup({}, { repositoryPageSize: 1 });
    await user.click(await screen.findByRole("button", { name: "Chọn repository" }, { timeout: 5000 }));
    await user.click(await screen.findByRole("button", { name: "Tải thêm" }));
    expect(await screen.findByRole("button", { name: "Chọn nhom-nexus/api" })).toBeInTheDocument();
    expect(integrationCalls.filter((call) => call.path.includes("/repositories"))).toHaveLength(2);
  });

  it("sends the leader to GitHub to install the app when there is no installation", async () => {
    const user = userEvent.setup();
    setup({}, { installations: [] });
    await user.click(await screen.findByRole("button", { name: "Chọn repository" }, { timeout: 5000 }));
    await user.click(await screen.findByRole("button", { name: "Cài ứng dụng trên GitHub" }));
    await waitFor(() => expect(redirectToExternal).toHaveBeenCalledWith(expect.stringContaining("github.com/apps/utask/installations/new")));
  });

  it("asks to connect a GitHub account first when none is linked", async () => {
    const user = userEvent.setup();
    setup({}, { account: undefined });
    await user.click(await screen.findByRole("button", { name: "Chọn repository" }, { timeout: 5000 }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByRole("link", { name: "Kết nối GitHub" })).toHaveAttribute("href", "/settings/integrations");
  });

  it("explains a generation conflict in Vietnamese", async () => {
    const user = userEvent.setup();
    setup({ repositoryWriteError: { status: 409, code: "CONNECTION_GENERATION_MISMATCH", message: "stale generation" } });
    await user.click(await screen.findByRole("button", { name: "Chọn repository" }, { timeout: 5000 }));
    await user.click(await screen.findByRole("button", { name: "Chọn nhom-nexus/nexus" }));
    expect(await screen.findByText(/vừa được người khác thay đổi/)).toBeInTheDocument();
    expect(screen.queryByText("stale generation")).not.toBeInTheDocument();
  });

  it("disconnects after confirmation", async () => {
    const user = userEvent.setup();
    const { calls } = setup({ repository: buildRepository({ status: "CONNECTED", github_repo_owner: "nhom-nexus", github_repo_name: "nexus", connection_generation: 1 }) });
    await user.click(await screen.findByRole("button", { name: "Ngắt kết nối" }, { timeout: 5000 }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Ngắt kết nối" }));
    await waitFor(() => expect(writes(calls).map((call) => call.method)).toEqual(["DELETE"]));
    expect(writes(calls)[0].idempotencyKey).toBeTruthy();
  });
});
