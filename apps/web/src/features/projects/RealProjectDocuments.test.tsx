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
  buildAttachment,
  buildProject,
  buildProjectMember,
  STORAGE_ORIGIN,
  workHandlers,
  type WorkCall,
  type WorkFixture,
} from "@/test/workHandlers";

const FIND = { timeout: 5000 };

function setup(fixture: Partial<WorkFixture> = {}, session: typeof leaderTestSession | typeof memberTestSession = memberTestSession) {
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
      actorId: session === memberTestSession ? MEMBER_ID : LEADER_ID,
      calls,
      ...fixture,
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

describe("Project documents on the info page", () => {
  it("lets a member upload a file to the project, then lists it", async () => {
    const user = userEvent.setup();
    const { calls } = setup();
    const input = await screen.findByLabelText("Chọn tệp đính kèm", undefined, FIND);
    await user.upload(input, new File([new Uint8Array(2048)], "de-cuong.pdf", { type: "application/pdf" }));

    expect(await screen.findByText("de-cuong.pdf", undefined, FIND)).toBeInTheDocument();
    const writes = calls.filter((call) => call.method !== "GET").map((call) => `${call.method} ${call.path.replace(/new-\d+$/, "new")}`);
    expect(writes).toEqual([
      "POST /projects/project-1/attachments/presigned-url/",
      "PUT /storage/upload/attachment-new",
      "POST /projects/project-1/attachments/",
    ]);
  });

  it("blocks a file type the server would refuse without calling it", async () => {
    const user = userEvent.setup({ applyAccept: false });
    const { calls } = setup();
    const input = await screen.findByLabelText("Chọn tệp đính kèm", undefined, FIND);
    await user.upload(input, new File(["x"], "setup.exe", { type: "application/x-msdownload" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Chỉ nhận");
    expect(calls.some((call) => call.path.includes("presigned-url"))).toBe(false);
  });

  it("opens a fresh download link and removes a document after confirming", async () => {
    const user = userEvent.setup();
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    const row = buildAttachment({ id: "doc-1", task_id: null, project_id: "project-1", file_name: "ke-hoach.pdf", content_type: "application/pdf" });
    setup({ attachments: [row] });

    await user.click(await screen.findByRole("button", { name: "Tải ke-hoach.pdf" }, FIND));
    await waitFor(() => expect(open).toHaveBeenCalledWith(`${STORAGE_ORIGIN}/download/doc-1`, "_blank", "noopener,noreferrer"));
    open.mockRestore();

    await user.click(screen.getByRole("button", { name: "Xóa ke-hoach.pdf" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/gỡ khỏi dự án/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Xóa tệp" }));
    await waitFor(() => expect(screen.queryByText("ke-hoach.pdf")).not.toBeInTheDocument());
  });

  it("only lists and downloads once the project is archived", async () => {
    const row = buildAttachment({ id: "doc-1", task_id: null, project_id: "project-1", file_name: "ke-hoach.pdf" });
    setup({ projects: [buildProject({ id: "project-1", archived_at: "2026-10-01T00:00:00Z" })], attachments: [row] }, leaderTestSession);

    expect(await screen.findByText("ke-hoach.pdf", undefined, FIND)).toBeInTheDocument();
    expect(screen.queryByLabelText("Chọn tệp đính kèm")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Xóa ke-hoach.pdf" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tải ke-hoach.pdf" })).toBeInTheDocument();
  });
});
