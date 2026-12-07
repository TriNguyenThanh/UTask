import { waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AiProjectDirectory } from "@/features/ai-assistant/data/AiProjectDirectory";
import { getProjectDirectory, resetProjectDirectory } from "@/features/ai-assistant/data/projectDirectory";
import { LEADER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildGroup, buildMember, classroomHandlers } from "@/test/classroomHandlers";
import { leaderTestSession, renderApp } from "@/test/render";
import { buildProject, workHandlers } from "@/test/workHandlers";

const DEMO_ENDPOINT = "/api/work/api/v1/projects";
const WORK_ENDPOINT = "/api/work/projects/";

function recordRequests() {
  const paths: string[] = [];
  const record = ({ request }: { request: Request }) => {
    paths.push(new URL(request.url).pathname);
  };
  server.events.on("request:start", record);
  return { paths, stop: () => server.events.removeListener("request:start", record) };
}

describe("project directory source", () => {
  beforeEach(() => resetProjectDirectory());
  afterEach(() => resetProjectDirectory());

  it("reads only the demo project list when Work is not a real service", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "");
    const requests = recordRequests();
    renderApp(<AiProjectDirectory />, { session: leaderTestSession });

    await waitFor(() => expect(getProjectDirectory().status).toBe("ready"));

    expect(getProjectDirectory().entries.length).toBeGreaterThan(0);
    expect(requests.paths).toContain(DEMO_ENDPOINT);
    expect(requests.paths).not.toContain(WORK_ENDPOINT);
    requests.stop();
  });

  it("reads only the Work project list when Work is a real service", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom,work");
    server.use(
      ...workHandlers({ projects: [buildProject({ name: "Dự án thật", identifier: "REAL" })] }),
      ...classroomHandlers({
        classes: [buildClass()],
        courses: [buildCourse()],
        groups: { "class-1": [buildGroup()] },
        members: { "group-1": [buildMember({ user_id: LEADER_ID, role: "LEADER" })] },
      }),
      ...createAuthHandlers("default", createMemoryRepository("default")),
    );
    const requests = recordRequests();
    renderApp(<AiProjectDirectory />, { session: leaderTestSession });

    await waitFor(() => expect(getProjectDirectory().status).toBe("ready"));

    expect(getProjectDirectory().entries.map((entry) => entry.name)).toContain("Dự án thật");
    expect(requests.paths).toContain(WORK_ENDPOINT);
    expect(requests.paths).not.toContain(DEMO_ENDPOINT);
    requests.stop();
  });
});
