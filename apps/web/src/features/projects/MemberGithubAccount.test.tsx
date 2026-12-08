import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { LEADER_ID, MEMBER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildGroup, classroomHandlers } from "@/test/classroomHandlers";
import { leaderTestSession, memberTestSession, renderAppRoutes } from "@/test/render";
import { buildProject, buildProjectMember, workHandlers, type WorkCall } from "@/test/workHandlers";

const FIND = { timeout: 5000 };

function setup(session: typeof leaderTestSession | typeof memberTestSession, verifiedMember = false) {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom,work");
  const calls: WorkCall[] = [];
  server.use(
    ...workHandlers({
      projects: [buildProject({ id: "project-1" })],
      members: {
        "project-1": [
          buildProjectMember({ user_id: LEADER_ID, role: "LEADER", display_name: "Nguyễn Hoàng Nam" }),
          buildProjectMember({
            id: "pm-2",
            user_id: MEMBER_ID,
            role: "MEMBER",
            display_name: "Đặng Thảo Linh",
            github_username: verifiedMember ? "linh-dev" : null,
            is_github_verified: verifiedMember,
          }),
        ],
      },
      actorId: session === memberTestSession ? MEMBER_ID : LEADER_ID,
      calls,
    }),
    ...classroomHandlers({
      classes: [buildClass({ id: "class-1" })],
      courses: [buildCourse({ id: "course-1" })],
      groups: { "class-1": [buildGroup({ id: "group-1", class_section: "class-1" })] },
    }),
    ...createAuthHandlers("default", createMemoryRepository("default")),
  );
  return { calls, ...renderAppRoutes("/projects/project-1/info", session) };
}

describe("GitHub account in the members table", () => {
  it("lets a member declare their own GitHub name", async () => {
    const user = userEvent.setup();
    const { calls } = setup(memberTestSession);
    await user.click(await screen.findByRole("button", { name: "Khai báo" }, FIND));
    await user.type(screen.getByLabelText("Tên tài khoản GitHub"), "@linh-dev");
    await user.click(screen.getByRole("button", { name: "Lưu" }));

    expect(await screen.findByText("@linh-dev", undefined, FIND)).toBeInTheDocument();
    expect(screen.getByText("Chưa xác minh")).toBeInTheDocument();
    const patch = calls.find((call) => call.method === "PATCH" && call.path.endsWith("/github/"));
    expect(patch?.body).toEqual({ github_username: "linh-dev" });
  });

  it("does not let a member edit a name that is already verified", async () => {
    setup(memberTestSession, true);
    expect(await screen.findByText("Đã xác minh", undefined, FIND)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sửa" })).not.toBeInTheDocument();
  });

  it("lets the leader remind an unverified member once", async () => {
    const user = userEvent.setup();
    const { calls } = setup(leaderTestSession);
    const row = (await screen.findByText("Đặng Thảo Linh", undefined, FIND)).closest("tr")!;
    await user.click(within(row).getByRole("button", { name: "Nhắc xác minh" }));

    await waitFor(() => expect(within(row).getByRole("button", { name: "Đã nhắc" })).toBeDisabled());
    expect(calls.filter((call) => call.path.endsWith("/request-verification/"))).toHaveLength(1);
    expect(within(row).queryByRole("button", { name: "Khai báo" })).not.toBeInTheDocument();
  });
});
