import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LEADER_ID, MEMBER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildGroup, classroomHandlers } from "@/test/classroomHandlers";
import { leaderTestSession, memberTestSession, renderAppRoutes } from "@/test/render";
import { setViewportWidth } from "@/test/viewport";
import { buildDefaultStates, buildProject, buildProjectMember, buildSprint, workHandlers } from "@/test/workHandlers";

const OPEN_NAME = "Mở trợ lý UTask";
const PANEL_NAME = "Trợ lý UTask";
const COMPOSER_NAME = "Nội dung câu hỏi";
/** Chỉ tìm trong bong bóng tin nhắn: vùng thông báo ẩn cũng đọc lại nguyên câu trả lời. */
const BUBBLE = { selector: "p" } as const;
const BOARD = "/projects/project-1/board";
const INFO = "/projects/project-1/info";

async function openAssistant(
  session: typeof leaderTestSession | typeof memberTestSession = leaderTestSession,
  { width = 1600, services = "auth,classroom,work,ai" } = {},
) {
  vi.stubEnv("VITE_REAL_SERVICES", services);
  setViewportWidth(width);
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
      userNames: { [LEADER_ID]: "Nguyễn Hoàng Nam", [MEMBER_ID]: "Đặng Thảo Linh" },
      sprints: [buildSprint({ id: "s1", name: "Sprint 1", status: "ACTIVE" })],
      tasks: [],
    }),
    ...classroomHandlers({
      classes: [buildClass({ id: "class-1" })],
      courses: [buildCourse({ id: "course-1" })],
      groups: { "class-1": [buildGroup({ id: "group-1", class_section: "class-1" })] },
    }),
    ...createAuthHandlers("default", createMemoryRepository("default")),
  );
  const view = renderAppRoutes(BOARD, session);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: OPEN_NAME }, { timeout: 5000 }));
  const panel = await screen.findByRole(width >= 1024 ? "complementary" : "dialog", { name: PANEL_NAME });
  return { ...view, user, panel };
}

async function ask(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(screen.getByRole("textbox", { name: COMPOSER_NAME }), `${text}{Enter}`);
}

async function expectFocusedSection(id: string) {
  await waitFor(() => expect(document.activeElement?.id).toBe(id), { timeout: 5000 });
}

describe("AI assistant deep navigation", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.spyOn(Math, "random").mockReturnValue(0);
  });
  afterEach(() => {
    vi.restoreAllMocks();
    setViewportWidth(1024);
  });

  it("opens the project page and puts focus on the members section while the docked chat stays open", async () => {
    const { user, panel, router } = await openAssistant();

    await ask(user, "mở thành viên dự án này");

    await waitFor(() => expect(router.state.location.pathname).toBe(INFO));
    await expectFocusedSection("project-members");
    expect(router.state.location.state).toBeNull();
    expect(screen.getByRole("complementary", { name: PANEL_NAME })).toBe(panel);
  });

  it("lets Back return to the page the user came from, without an extra history entry for the assistant", async () => {
    const { user, router } = await openAssistant();

    await ask(user, "mở thành viên dự án này");
    await expectFocusedSection("project-members");
    await waitFor(() => expect(router.state.location.state).toBeNull());

    await router.navigate(-1);

    await waitFor(() => expect(router.state.location.pathname).toBe(BOARD));
  });

  it("lets the leader reach the archive section", async () => {
    const { user, router } = await openAssistant();

    await ask(user, "mở lưu trữ dự án");

    await waitFor(() => expect(router.state.location.pathname).toBe(INFO));
    await expectFocusedSection("project-archive");
  });

  it("refuses to open the archive section for a member and stays on the page", async () => {
    const { user, panel, router } = await openAssistant(memberTestSession);

    await ask(user, "mở lưu trữ dự án");

    expect(await within(panel).findByText("Bạn không có quyền mở Lưu trữ dự án.", BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(BOARD);
  });

  it("reaches the risk section when the AI features are on, and says they are off otherwise", async () => {
    const on = await openAssistant();
    await ask(on.user, "mở rủi ro dự án");
    await expectFocusedSection("project-risk");
    on.unmount();

    const off = await openAssistant(leaderTestSession, { services: "auth,classroom,work" });
    await ask(off.user, "mở rủi ro dự án");

    expect(await within(off.panel).findByText("Phần Rủi ro dự án chưa bật trong phiên bản này.", BUBBLE)).toBeInTheDocument();
    expect(off.router.state.location.pathname).toBe(BOARD);
  });

  it("closes the full-screen chat before the route changes, then focuses the section and keeps the conversation", async () => {
    const { user, router } = await openAssistant(leaderTestSession, { width: 600 });
    let dialogWhenRouteChanged: HTMLElement | null | undefined;
    router.subscribe((state) => {
      if (state.location.pathname === INFO && dialogWhenRouteChanged === undefined) {
        dialogWhenRouteChanged = screen.queryByRole("dialog");
      }
    });

    await ask(user, "mở thành viên dự án này");

    await waitFor(() => expect(router.state.location.pathname).toBe(INFO));
    expect(dialogWhenRouteChanged).toBeNull();
    await expectFocusedSection("project-members");

    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    const reopened = await screen.findByRole("dialog", { name: PANEL_NAME });
    expect(within(reopened).getByText("mở thành viên dự án này", BUBBLE)).toBeInTheDocument();
    expect(within(reopened).getByText(/^Đang mở Thông tin dự án/, BUBBLE)).toBeInTheDocument();
  });

  it("opens a work item through the existing issue panel parameter and keeps the key that closes it with Back", async () => {
    const { user, router } = await openAssistant();

    await ask(user, "mở NEXUS-12");

    await waitFor(() => expect(router.state.location.search).toBe("?issue=NEXUS-12"));
    await waitFor(() => expect(router.state.location.state).toEqual({ issueOpenedInApp: true }));
    expect(router.state.location.pathname).toBe(BOARD);
  });

  it("tells the user in the conversation when the section never shows up, instead of reporting success", async () => {
    const original = document.getElementById.bind(document);
    vi.spyOn(document, "getElementById").mockImplementation((id) => (id === "project-members" ? null : original(id)));
    const { user, panel, router } = await openAssistant();

    await ask(user, "mở thành viên dự án này");

    await waitFor(() => expect(router.state.location.pathname).toBe(INFO));
    expect(
      await within(panel).findByText("Đã mở trang nhưng chưa tìm thấy phần bạn cần.", BUBBLE, { timeout: 8000 }),
    ).toBeInTheDocument();
    expect(router.state.location.state).toBeNull();
  }, 15000);

  it("announces the failure to screen readers even though the full-screen chat closed for the navigation", async () => {
    const original = document.getElementById.bind(document);
    vi.spyOn(document, "getElementById").mockImplementation((id) => (id === "project-members" ? null : original(id)));
    const { user } = await openAssistant(leaderTestSession, { width: 600 });

    await ask(user, "mở thành viên dự án này");

    await waitFor(
      () =>
        expect(screen.getAllByRole("status").map((region) => region.textContent)).toContain(
          "Đã mở trang nhưng chưa tìm thấy phần bạn cần.",
        ),
      { timeout: 8000 },
    );
    expect(screen.queryByRole("dialog")).toBeNull();
  }, 15000);
});
