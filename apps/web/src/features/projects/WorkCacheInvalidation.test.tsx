import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { myWorkKeys } from "@/features/my-work/queries";
import { newIdempotencyKey } from "@/lib/api/idempotency";
import { workKeys } from "@/lib/query/workHooks";
import { useCreateTask } from "@/lib/query/workWriteHooks";
import { LEADER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { envelopeError } from "@/test/classroomHandlers";
import { leaderTestSession, renderApp } from "@/test/render";
import { buildDefaultStates, buildProject, buildProjectMember, workHandlers } from "@/test/workHandlers";

afterEach(() => vi.unstubAllEnvs());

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

const refusals: number[] = [];

function serveCreateFailure(status: number, code: string) {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,work");
  refusals.length = 0;
  server.use(
    // First in the list so it takes precedence over the default create handler below.
    http.post("/api/work/projects/:projectId/tasks/", () => {
      refusals.push(status);
      return envelopeError(status, code, "Từ chối thử nghiệm.");
    }),
    ...workHandlers({
      projects: [buildProject({ id: "project-1" })],
      states: buildDefaultStates(),
      meTasks: [],
      members: { "project-1": [buildProjectMember({ user_id: LEADER_ID, role: "LEADER" })] },
    }),
    ...createAuthHandlers("default", createMemoryRepository("default")),
  );
}

async function pressCreateWithSeededCaches() {
  const { queryClient } = renderApp(<CreateTaskButton />, {
    session: leaderTestSession,
    routes: [{ path: "/", element: <CreateTaskButton /> }],
  });
  const boardKey = workKeys.board(LEADER_ID, "project-1");
  await act(async () => {
    queryClient.setQueryData(boardKey, { columns: [] });
    queryClient.setQueryData(myWorkKeys.overview, { tasks: [] });
  });
  await userEvent.click(screen.getByRole("button", { name: "Tạo việc" }));
  return { queryClient, boardKey };
}

describe("a refused Work write and the client caches", () => {
  it("refreshes the board and My Work after a version conflict, so the next attempt uses current data", async () => {
    serveCreateFailure(409, "VERSION_CONFLICT");
    const { queryClient, boardKey } = await pressCreateWithSeededCaches();

    await waitFor(() => expect(queryClient.getQueryState(boardKey)?.isInvalidated).toBe(true), { timeout: 5000 });
    expect(queryClient.getQueryState(myWorkKeys.overview)?.isInvalidated).toBe(true);
  });

  it("keeps the caches untouched when the server refuses the input itself", async () => {
    serveCreateFailure(400, "VALIDATION_ERROR");
    const { queryClient, boardKey } = await pressCreateWithSeededCaches();
    // Prove the refusal really reached the client before concluding the caches stayed untouched.
    await waitFor(() => expect(refusals).toEqual([400]));
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 300));
    });
    expect(queryClient.getQueryState(boardKey)?.isInvalidated).toBeFalsy();
    expect(queryClient.getQueryState(myWorkKeys.overview)?.isInvalidated).toBeFalsy();
  });
});
