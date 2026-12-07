import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getCourseDirectory } from "@/features/ai-assistant/data/courseDirectory";
import { getProjectDirectory } from "@/features/ai-assistant/data/projectDirectory";
import { server } from "@/mocks/server";
import { teacherKeys } from "@/lib/query/teacherFlowHooks";
import type { AuthSession } from "@/features/auth/types";
import { leaderTestSession, memberTestSession, renderAppRoutes, teacherTestSession } from "@/test/render";
import { axeViolations } from "@/test/axe";
import { setViewportWidth } from "@/test/viewport";

const OPEN_NAME = "Mở trợ lý UTask";
const CLOSE_NAME = "Đóng trợ lý";
const PANEL_NAME = "Trợ lý UTask";
const COMPOSER_NAME = "Nội dung câu hỏi";
/** Chỉ tìm trong bong bóng tin nhắn: vùng thông báo ẩn cũng đọc lại nguyên câu trả lời. */
const BUBBLE = { selector: "p" } as const;
const PROJECTS_ENDPOINT = "/api/work/api/v1/projects";
/** Độ trễ giả lập lớn nhất của adapter khi `Math.random()` trả 1. */
const LONGEST_REPLY_MS = 600;

async function openAssistant(route: string, session: AuthSession = leaderTestSession) {
  setViewportWidth(1600);
  const view = renderAppRoutes(route, session);
  const launcher = await screen.findByRole("button", { name: OPEN_NAME });
  const user = userEvent.setup();
  await user.click(launcher);
  const panel = await screen.findByRole("complementary", { name: PANEL_NAME });
  return { ...view, user, panel };
}

async function ask(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(screen.getByRole("textbox", { name: COMPOSER_NAME }), `${text}{Enter}`);
}

function projectSummary(projectId: string, name: string, key: string) {
  return {
    projectId,
    projectKey: key,
    name,
    courseCode: "SE330",
    courseName: "Đồ án",
    instructorName: "TS. A",
    teamName: "Team",
    role: "leader",
    archived: false,
    sprint: null,
    repository: null,
  };
}

describe("AI assistant navigation", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.spyOn(Math, "random").mockReturnValue(0);
  });
  afterEach(() => {
    vi.restoreAllMocks();
    setViewportWidth(1024);
  });

  it("opens a page on a clear command and says so", async () => {
    const { user, panel, router } = await openAssistant("/projects");

    await ask(user, "mở my work");

    expect(await within(panel).findByText("Đang mở Bàn làm việc.", BUBBLE)).toBeInTheDocument();
    await waitFor(() => expect(router.state.location.pathname).toBe("/my-work"));
  });

  it("answers a question about location with a card and moves only after the click", async () => {
    const { user, panel, router } = await openAssistant("/my-work");

    await ask(user, "Danh sách dự án ở đâu?");

    expect(await within(panel).findByText(/Mình tìm thấy Danh sách dự án/, BUBBLE)).toBeInTheDocument();
    expect(await axeViolations(panel)).toEqual([]);
    expect(router.state.location.pathname).toBe("/my-work");

    await user.click(within(panel).getByRole("button", { name: "Đi đến" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/projects"));
    expect(await within(panel).findByText("Đang mở Danh sách dự án.", BUBBLE)).toBeInTheDocument();
  });

  it("keeps answering general questions instead of navigating", async () => {
    const { user, panel, router } = await openAssistant("/my-work");

    await ask(user, "Backlog là gì?");

    expect(await within(panel).findByText(/Backlog là danh sách các công việc/, BUBBLE)).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Đi đến" })).not.toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/my-work");
  });

  it("does not move when the request is negated", async () => {
    const { user, panel, router } = await openAssistant("/my-work");

    await ask(user, "đừng mở bảng công việc");

    expect(await within(panel).findByText(/Mình chưa rõ bạn muốn gì/, BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/my-work");
  });

  it("refuses the teacher area to a student and stays where it is", async () => {
    const { user, panel, router } = await openAssistant("/my-work");

    await ask(user, "mở khu giảng viên");

    expect(await within(panel).findByText("Bạn không có quyền mở Khu giảng viên.", BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/my-work");
  });

  it("asks for a project when none is open", async () => {
    const { user, panel, router } = await openAssistant("/my-work");

    await ask(user, "mở bảng công việc");

    expect(await within(panel).findByText(/Bạn đang không ở trong dự án nào/, BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/my-work");
  });

  it("asks which project when two share a name and opens the one chosen", async () => {
    server.use(
      http.get(PROJECTS_ENDPOINT, () =>
        HttpResponse.json([projectSummary("p-a", "Thư viện số", "LIBA"), projectSummary("p-b", "Thư viện số", "LIBB")]),
      ),
    );
    const { user, panel, router } = await openAssistant("/my-work");

    await waitFor(() => expect(getProjectDirectory().entries).toHaveLength(2));
    await ask(user, "mở dự án Thư viện số");
    expect(await within(panel).findByText("Có 2 dự án trùng tên. Bạn chọn giúp mình:", BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/my-work");

    await user.click(within(panel).getByRole("button", { name: "Thư viện số (LIBB)" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/projects/p-b/board"));
    expect(within(panel).getByRole("button", { name: "Thư viện số (LIBA)" })).toHaveAttribute("aria-disabled", "true");
  });

  it("says the project list is still loading instead of guessing", async () => {
    server.use(http.get(PROJECTS_ENDPOINT, async () => {
      await delay("infinite");
      return HttpResponse.json([]);
    }));
    const { user, panel, router } = await openAssistant("/my-work");

    await ask(user, "mở dự án nexus");

    expect(await within(panel).findByText(/đang tải danh sách dự án/, BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/my-work");
  });

  it("leaves a card instead of moving when the chat was closed before the answer arrived", async () => {
    vi.spyOn(Math, "random").mockReturnValue(1);
    const { user, panel, router } = await openAssistant("/projects");

    await ask(user, "mở my work");
    await user.click(within(panel).getByRole("button", { name: CLOSE_NAME }));
    await new Promise((resolve) => setTimeout(resolve, LONGEST_REPLY_MS + 100));
    expect(router.state.location.pathname).toBe("/projects");

    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    const reopened = await screen.findByRole("complementary", { name: PANEL_NAME });
    expect(await within(reopened).findByText(/Mình tìm thấy Bàn làm việc/, BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/projects");

    await user.click(within(reopened).getByRole("button", { name: "Đi đến" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/my-work"));
  });

  it("still finds a project by name when the chat was closed while the answer was on its way", async () => {
    vi.spyOn(Math, "random").mockReturnValue(1);
    const { user, panel, router } = await openAssistant("/my-work");
    await waitFor(() => expect(getProjectDirectory().status).toBe("ready"));

    await ask(user, "mở dự án nexus");
    await user.click(within(panel).getByRole("button", { name: CLOSE_NAME }));
    await new Promise((resolve) => setTimeout(resolve, LONGEST_REPLY_MS + 100));
    await user.click(screen.getByRole("button", { name: OPEN_NAME }));

    const reopened = await screen.findByRole("complementary", { name: PANEL_NAME });
    expect(await within(reopened).findByText(/Mình tìm thấy Bảng công việc dự án/, BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/my-work");
  });

  it("does not open the old target when the user changed page while waiting", async () => {
    const { user, panel, router } = await openAssistant("/my-work");

    await ask(user, "mở danh sách dự án");
    await router.navigate("/notifications");

    expect(await within(panel).findByText(/Bạn đã chuyển sang Thông báo/, BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/notifications");
    expect(within(panel).getByRole("button", { name: "Đi đến" })).not.toHaveAttribute("aria-disabled", "true");
  });

  it("forgets the old project once the user leaves it", async () => {
    const { user, panel, router } = await openAssistant("/projects/project-nexus/board");
    await screen.findByRole("heading", { level: 1 });

    await router.navigate("/my-work");
    await ask(user, "mở backlog");

    expect(await within(panel).findByText(/Bạn đang không ở trong dự án nào/, BUBBLE)).toBeInTheDocument();
  });

  it("opens the board of the project being viewed", async () => {
    const { user, panel, router } = await openAssistant("/projects/project-nexus/backlog");
    await screen.findByRole("heading", { level: 1 });

    await ask(user, "mở bảng công việc");

    expect(await within(panel).findByText(/Đang mở Bảng công việc dự án/, BUBBLE)).toBeInTheDocument();
    await waitFor(() => expect(router.state.location.pathname).toBe("/projects/project-nexus/board"));
  });

  it("does not let a member open project settings", async () => {
    const { user, panel, router } = await openAssistant("/projects/project-nexus/board", memberTestSession);
    await screen.findByRole("heading", { level: 1 });

    await ask(user, "mở cài đặt dự án");

    expect(await within(panel).findByText("Bạn không có quyền mở Cài đặt dự án.", BUBBLE)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/projects/project-nexus/board");
  });

  it("does not load the project list while the chat is closed", async () => {
    const requests: string[] = [];
    const record = ({ request }: { request: Request }) => {
      requests.push(new URL(request.url).pathname);
    };
    server.events.on("request:start", record);
    setViewportWidth(1600);
    renderAppRoutes("/notifications", leaderTestSession);
    await screen.findByRole("navigation", { name: "Điều hướng chính" });
    await new Promise((resolve) => setTimeout(resolve, 300));
    expect(requests).not.toContain(PROJECTS_ENDPOINT);

    await userEvent.setup().click(screen.getByRole("button", { name: OPEN_NAME }));
    await waitFor(() => expect(requests).toContain(PROJECTS_ENDPOINT));
    server.events.removeListener("request:start", record);
  });

  describe("teacher", () => {
    it("opens the class list for a teacher", async () => {
      const { user, panel, router } = await openAssistant("/teacher", teacherTestSession);

      await ask(user, "mở lớp phụ trách");

      expect(await within(panel).findByText("Đang mở Lớp phụ trách.", BUBBLE)).toBeInTheDocument();
      await waitFor(() => expect(router.state.location.pathname).toBe("/teacher/courses"));
    });

    it("does not open a class card after the class was taken away from the teacher", async () => {
      const { user, panel, router, queryClient } = await openAssistant("/teacher/courses", teacherTestSession);
      await waitFor(() => expect(getCourseDirectory().status).toBe("ready"));
      await ask(user, "Tổng quan lớp IT3090 ở đâu?");
      await within(panel).findByRole("button", { name: "Đi đến" });
      queryClient.setQueryData(teacherKeys.courses(teacherTestSession.user.id), { courses: [] });

      await user.click(within(panel).getByRole("button", { name: "Đi đến" }));

      expect(await within(panel).findByText(/Mình chưa hiểu yêu cầu này/, BUBBLE)).toBeInTheDocument();
      expect(router.state.location.pathname).toBe("/teacher/courses");
      expect(within(panel).getByRole("button", { name: "Đi đến" })).toHaveAttribute("aria-disabled", "true");
    });
  });
});
