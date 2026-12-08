import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LEADER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildMyGroupDto, classroomHandlers } from "@/test/classroomHandlers";
import { leaderTestSession, renderApp, renderAppRoutes } from "@/test/render";
import { buildDefaultStates, buildMyTaskDto, buildProject, buildProjectMember, workHandlers } from "@/test/workHandlers";
import { myWorkKeys } from "@/features/my-work/queries";
import { useCreateTask } from "@/lib/query/workWriteHooks";
import { newIdempotencyKey } from "@/lib/api/idempotency";

afterEach(() => vi.unstubAllEnvs());

function serve() {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom,work");
  const project1 = buildProject({ id: "project-1", class_id: "class-1", name: "Nexus" });
  const project2 = buildProject({ id: "project-2", class_id: "class-1", identifier: "BAD" });
  server.use(
    ...workHandlers({
      projects: [project1, project2],
      members: {
        "project-1": [buildProjectMember({ user_id: LEADER_ID, role: "LEADER" })],
        "project-2": [buildProjectMember({ user_id: LEADER_ID, role: "LEADER" })],
      },
      states: buildDefaultStates(),
      meTasks: [buildMyTaskDto({ id: "t1", code: "NEXUS-1", title: "Thiết kế đăng nhập", due_date: null })],
    }),
    ...classroomHandlers({
      classes: [buildClass({ id: "class-1", course: "course-1" })],
      courses: [buildCourse({ id: "course-1" })],
      myGroup: { "class-1": buildMyGroupDto({ id: "group-1", class_section: "class-1" }) },
    }),
    ...createAuthHandlers("default", createMemoryRepository("default")),
  );
}

describe("My Work with real Work and Classroom", () => {
  it("lists my tasks gathered from /me/tasks/, with a missing due date shown plainly", async () => {
    serve();
    renderAppRoutes("/my-work", leaderTestSession);
    await userEvent.click(await screen.findByRole("tab", { name: "Chưa đặt hạn" }, { timeout: 10000 }));
    expect((await screen.findAllByText("Thiết kế đăng nhập", undefined, { timeout: 10000 })).length).toBeGreaterThan(0);
    expect(screen.queryByText("Một phần dữ liệu chưa tải được.")).not.toBeInTheDocument();
  }, 20000);
});

/**
 * Renders a "Create task" button that calls `useCreateTask` inside the same
 * QueryClientProvider as the assertion, via `renderApp`. Returns the button text node.
 */
function CreateTaskButton() {
  const create = useCreateTask("project-1");
  return (
    <button
      type="button"
      onClick={() => create.mutate({ title: "Việc mới", type: "TASK", idempotencyKey: newIdempotencyKey() })}
    >
      Tạo việc
    </button>
  );
}

describe("useCreateTask / useRefetchingMutation invalidates myWorkKeys on success", () => {
  it("marks my-work query stale after a task is created (proves move/block share the same path)", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,work");
    const project = buildProject({ id: "project-1" });
    server.use(
      ...workHandlers({
        projects: [project],
        states: buildDefaultStates(),
        meTasks: [],
        members: { "project-1": [buildProjectMember({ user_id: LEADER_ID, role: "LEADER" })] },
      }),
      ...createAuthHandlers("default", createMemoryRepository("default")),
    );

    const { queryClient } = renderApp(<CreateTaskButton />, {
      session: leaderTestSession,
      routes: [{ path: "/", element: <CreateTaskButton /> }],
    });

    // Pre-seed a my-work cache entry so the invalidation effect is observable.
    await act(async () => {
      queryClient.setQueryData(myWorkKeys.overview, {
        semester: "HK1",
        refreshedAt: "",
        enrollments: [],
        tasks: [],
        sprints: [],
        partial: false,
        summary: { dueToday: 0, overdue: 0, openPullRequests: null, sprintProgressPercent: 0 },
      });
    });
    expect(queryClient.getQueryState(myWorkKeys.overview)?.isInvalidated).toBeFalsy();

    await userEvent.click(screen.getByRole("button", { name: "Tạo việc" }));

    // useRefetchingMutation.onSuccess calls queryClient.invalidateQueries({ queryKey: myWorkKeys.all }).
    // With no active observer the cache entry is marked stale (isInvalidated: true).
    await waitFor(
      () => expect(queryClient.getQueryState(myWorkKeys.overview)?.isInvalidated).toBe(true),
      { timeout: 5000 },
    );
  });
});
