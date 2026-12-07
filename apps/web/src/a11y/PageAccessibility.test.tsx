import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { axeViolations } from "@/test/axe";
import { adminTestSession, leaderTestSession, renderAppRoutes, teacherTestSession } from "@/test/render";

const PAGES: { name: string; path: string; session?: typeof leaderTestSession }[] = [
  { name: "dashboard", path: "/" },
  { name: "projects list", path: "/projects" },
  { name: "board", path: "/projects/project-nexus/board" },
  { name: "backlog", path: "/projects/project-nexus/backlog" },
  { name: "info", path: "/projects/project-nexus/info" },
  { name: "project settings", path: "/projects/project-nexus/settings" },
  { name: "code", path: "/projects/project-nexus/code" },
  { name: "notifications", path: "/notifications" },
  { name: "profile settings", path: "/settings/profile" },
  { name: "integrations settings", path: "/settings/integrations" },
  { name: "security settings", path: "/settings/security" },
  { name: "my work", path: "/my-work" },
  { name: "teacher", path: "/teacher/courses", session: teacherTestSession },
  { name: "admin users", path: "/admin/users", session: adminTestSession },
];

describe("axe: không vi phạm trợ năng trên các trang chính", () => {
  it.each(PAGES)("$name has no violations", async ({ path, session }) => {
    const { container } = renderAppRoutes(path, session ?? leaderTestSession);
    await screen.findByRole("main", undefined, { timeout: 5000 });
    await new Promise((resolve) => setTimeout(resolve, 1200));
    const violations = await axeViolations(container);
    expect(violations).toEqual([]);
  }, 20_000);
});
