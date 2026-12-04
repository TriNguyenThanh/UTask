import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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
  buildTask,
  workHandlers,
  type WorkCall,
  type WorkFixture,
} from "@/test/workHandlers";

function setup(fixture: Partial<WorkFixture> = {}, session: typeof leaderTestSession | typeof memberTestSession = leaderTestSession) {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom,work");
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
  return { calls, ...renderAppRoutes("/projects/project-1/settings", session) };
}

const writes = (calls: WorkCall[]) => calls.filter((call) => call.method !== "GET");

describe("Real project settings — workflow states", () => {
  it("lists the states in board order with their group and the default marker", async () => {
    setup();
    await screen.findByText("Code Review", undefined, { timeout: 5000 });
    const list = screen.getByRole("list", { name: "Danh sách trạng thái" });
    const names = within(list).getAllByRole("listitem").map((item) => item.querySelector(".font-medium")?.textContent);
    expect(names).toEqual(["Backlog", "To Do", "In Progress", "Code Review", "Done"]);
    expect(within(list).getAllByText("Mặc định")).toHaveLength(1);
  });

  it("adds a state at the end of the board", async () => {
    const user = userEvent.setup();
    const { calls } = setup();
    await user.type(await screen.findByLabelText("Tên trạng thái", undefined, { timeout: 5000 }), "Kiểm thử");
    await user.click(screen.getByRole("button", { name: "Thêm" }));
    await waitFor(() => expect(writes(calls)).toHaveLength(1));
    expect(writes(calls)[0]).toMatchObject({ method: "POST", path: "/projects/project-1/states/", body: { name: "Kiểm thử", group: "UNSTARTED", sequence: 6 } });
    expect(await screen.findByText("Kiểm thử")).toBeInTheDocument();
  });

  it("deletes a state and sends the chosen target for its tasks", async () => {
    const user = userEvent.setup();
    const { calls } = setup({ tasks: [buildTask({ id: "t1", state_id: "state-review" })] });
    await user.click(await screen.findByRole("button", { name: "Xóa trạng thái Code Review" }, { timeout: 5000 }));
    await user.click(screen.getByRole("button", { name: "Xóa trạng thái" }));
    await waitFor(() => expect(writes(calls)).toHaveLength(1));
    expect(writes(calls)[0].method).toBe("DELETE");
    expect(writes(calls)[0].path).toMatch(/states\/state-review\/\?target_state_id=state-todo/);
  });

  it("does not let the default state be deleted", async () => {
    setup();
    expect(await screen.findByRole("button", { name: "Xóa trạng thái To Do" }, { timeout: 5000 })).toBeDisabled();
  });

  it("shows a Vietnamese message when the write is refused", async () => {
    const user = userEvent.setup();
    setup({ writeError: { status: 403, code: "FORBIDDEN", message: "Forbidden" } });
    await user.type(await screen.findByLabelText("Tên trạng thái", undefined, { timeout: 5000 }), "Mới");
    await user.click(screen.getByRole("button", { name: "Thêm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Chỉ Trưởng nhóm được thay đổi cài đặt dự án");
  });
});
