import { http, HttpResponse } from "msw";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RouteObject } from "react-router-dom";

import { AuthenticatedLayout } from "@/app/layouts/AuthenticatedLayout";
import { RequireAuth } from "@/app/router/RequireAuth";
import { MyWorkPage } from "@/features/my-work/components/MyWorkPage";
import { createMyWorkHandlers } from "@/mocks/handlers/myWork";
import { createMemoryRepository } from "@/mocks/data/storage";
import type { MockScenario } from "@/mocks/scenarios";
import { renderApp } from "@/test/render";
import { server } from "@/mocks/server";

function useMyWorkScenario(scenario: MockScenario) {
  // Runtime handlers share a repository so account-bound fixtures and
  // session mutations (read state, disconnect) behave like the demo app.
  server.use(...createMyWorkHandlers(scenario, createMemoryRepository(scenario)));
}

function myWorkRoutes(): RouteObject[] {
  return [
    { path: "/login", element: <h1>Trang đăng nhập</h1> },
    {
      element: <RequireAuth><AuthenticatedLayout /></RequireAuth>,
      children: [
        { path: "/my-work", element: <MyWorkPage /> },
      ],
    },
  ];
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("my-work routing", () => {
  it("redirects anonymous users away from /my-work", async () => {
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      session: null,
      routes: myWorkRoutes(),
    });
    expect(await screen.findByRole("heading", { name: "Trang đăng nhập" })).toBeInTheDocument();
  });

  it("does not render my-work content for anonymous visitors", () => {
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      session: null,
      routes: myWorkRoutes(),
    });
    expect(screen.queryByRole("heading", { name: /Bàn làm việc của tôi/ })).not.toBeInTheDocument();
  });
});

describe("my-work mixed scenario", () => {
  it("renders tasks, sprints and pending state together", async () => {
    useMyWorkScenario("my-work-mixed");
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });

    expect(
      await screen.findByRole("heading", { name: /Bàn làm việc của tôi/ }),
    ).toBeInTheDocument();

    // Tasks from both assigned projects are aggregated (keys mirror real
    // workspace issues so task links stay valid).
    expect(screen.getAllByText("NEXUS-104").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/DELI-02/).length).toBeGreaterThan(0);

    // One leader course, one member course — both sprints visible.
    expect(screen.getByText(/Team NEXUS · Leader/)).toBeInTheDocument();
    expect(screen.getByText(/Team DELI · Member/)).toBeInTheDocument();

    // The latest-courses list shows each course with its own membership state.
    const courses = screen.getByRole("region", { name: "Môn học" });
    expect(within(courses).getByText("Chờ duyệt")).toBeInTheDocument();
    expect(within(courses).getByText("Cần lập nhóm")).toBeInTheDocument();
    expect(within(courses).getByRole("link", { name: "Kiểm thử Phần mềm SE331" })).toHaveAttribute(
      "href",
      "/courses/course-se331/team",
    );
  });
});

describe("my-work no-team scenario", () => {
  it("shows NoGroupHome with link to the team page when no enrollment has a group", async () => {
    useMyWorkScenario("my-work-no-team");
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });

    expect(await screen.findByText(/Bạn chưa có nhóm/i)).toBeInTheDocument();
    // Link points to the first class's team page, not the courses list.
    const link = screen.getByRole("link", { name: /Đến trang nhóm/i });
    expect(link.getAttribute("href")).toMatch(/^\/courses\/.+\/team$/);
    // No fabricated sprint or course-list UI.
    expect(screen.queryByText(/Tiến độ Sprint$/)).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Môn học" })).not.toBeInTheDocument();
  });
});

describe("my-work pending membership", () => {
  it("shows NoGroupHome because pending users have no confirmed group yet", async () => {
    useMyWorkScenario("my-work-pending-membership");
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });

    // Pending is treated as "no group" — link to team page so the user can check their request.
    expect(await screen.findByText(/Bạn chưa có nhóm/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Đến trang nhóm/i }).getAttribute("href")).toMatch(/\/team$/);
    // No "Vào Board" action for a user without a confirmed group.
    expect(screen.queryAllByRole("link", { name: /Vào Board/ })).toHaveLength(0);
  });
});

describe("task and sprint interplay", () => {
  it("keeps sprint section visible when today has no tasks", async () => {
    useMyWorkScenario("my-work-empty-tasks");
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });
    await screen.findByText(/Không có việc gì cần làm trong hôm nay/i);
    // Sprint rows still render.
    expect(screen.getByText(/Sprint 2/)).toBeInTheDocument();
    expect(screen.getByText(/Sprint 1/)).toBeInTheDocument();
  });

  it("surfaces overdue tasks in the overdue tab with a badge count", async () => {
    useMyWorkScenario("my-work-overdue");
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });
    const user = userEvent.setup();
    const overdueTab = await screen.findByRole("tab", { name: /Quá hạn/ });
    await user.click(overdueTab);

    // The overdue task appears with its overdue due-date text.
    expect(await screen.findByText("NEXUS-111")).toBeInTheDocument();
    expect(screen.getAllByText(/Quá hạn \d+ ngày/).length).toBeGreaterThan(0);
  });
});

describe("home without GitHub activity", () => {
  it("renders tasks and never shows or fails on the GitHub section", async () => {
    useMyWorkScenario("my-work-github-error");
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });

    expect(await screen.findByText("NEXUS-104")).toBeInTheDocument();
    expect(screen.queryByText(/Hoạt động GitHub/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Đồng bộ Webhook tự động/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Thử lại" })).not.toBeInTheDocument();
  });
});

describe("no courses onboarding", () => {
  it("shows the onboarding empty state with a real link to /courses", async () => {
    useMyWorkScenario("my-work-no-courses");
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });
    expect(
      await screen.findByText(/Bạn chưa có môn học trong học kỳ hiện tại/i),
    ).toBeInTheDocument();
    // A real link (not DisabledAction) must navigate to /courses.
    expect(screen.getByRole("link", { name: /Tham gia lớp/i })).toHaveAttribute("href", "/courses");
    expect(screen.queryByText("NEXUS-12")).not.toBeInTheDocument();
  });
});

/** Trả overview có enrollment "assigned" nhưng projectId là null. */
function overviewWithGroupNoProject() {
  return HttpResponse.json({
    semester: "HK1 2026–2027",
    refreshedAt: new Date().toISOString(),
    enrollments: [
      {
        courseId: "course-1",
        courseCode: "SE100",
        courseName: "Nhập môn SE",
        semester: "HK1 2026–2027",
        teamFormation: { mode: "self-select", registrationDeadline: null },
        projectId: null,
        membership: { status: "assigned", teamId: "g1", teamName: "Nhóm 1", role: "member" },
        formationClosed: false,
      },
    ],
    tasks: [],
    sprints: [],
    summary: { dueToday: 0, overdue: 0, openPullRequests: 0, sprintProgressPercent: 0 },
  });
}

describe("no project empty state", () => {
  it("shows NoProjectHome when assigned group has no project workspace", async () => {
    server.use(http.get("/api/work/api/v1/my-work/overview", overviewWithGroupNoProject));
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });
    expect(await screen.findByText(/Nhóm của bạn chưa có dự án/i)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Tham gia lớp/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Đến trang nhóm/i })).not.toBeInTheDocument();
  });
});

describe("openPullRequests stat tile", () => {
  it("hides the PR stat tile when openPullRequests is null (pending BE-10)", async () => {
    server.use(
      http.get("/api/work/api/v1/my-work/overview", () =>
        HttpResponse.json({
          semester: "HK1 2026–2027",
          refreshedAt: new Date().toISOString(),
          enrollments: [
            {
              courseId: "c1",
              courseCode: "SE100",
              courseName: "Nhập môn SE",
              semester: "HK1 2026–2027",
              teamFormation: { mode: "self-select", registrationDeadline: null },
              projectId: "p1",
              membership: { status: "assigned", teamId: "g1", teamName: "Nhóm 1", role: "member" },
            },
          ],
          tasks: [],
          sprints: [],
          summary: { dueToday: 0, overdue: 0, openPullRequests: null, sprintProgressPercent: 0 },
        }),
      ),
    );
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });
    await screen.findByText(/Không có việc gì cần làm trong hôm nay/i);
    expect(screen.queryByRole("status", { name: /PR đang mở/i })).not.toBeInTheDocument();
  });

  it("shows the PR stat tile when openPullRequests is a number", async () => {
    server.use(
      http.get("/api/work/api/v1/my-work/overview", () =>
        HttpResponse.json({
          semester: "HK1 2026–2027",
          refreshedAt: new Date().toISOString(),
          enrollments: [
            {
              courseId: "c1",
              courseCode: "SE100",
              courseName: "Nhập môn SE",
              semester: "HK1 2026–2027",
              teamFormation: { mode: "self-select", registrationDeadline: null },
              projectId: "p1",
              membership: { status: "assigned", teamId: "g1", teamName: "Nhóm 1", role: "member" },
            },
          ],
          tasks: [],
          sprints: [],
          summary: { dueToday: 0, overdue: 0, openPullRequests: 3, sprintProgressPercent: 0 },
        }),
      ),
    );
    renderApp(<RequireAuth><AuthenticatedLayout /></RequireAuth>, {
      route: "/my-work",
      routes: myWorkRoutes(),
    });
    expect(await screen.findByRole("status", { name: /3 Pull Request đang mở/i })).toBeInTheDocument();
  });
});