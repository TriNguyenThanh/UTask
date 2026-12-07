import { describe, expect, it } from "vitest";

import type { AiPageContext } from "@/features/ai-assistant/context/pageContext";
import type { CourseDirectoryEntry } from "@/features/ai-assistant/data/courseDirectory";
import type { ProjectDirectoryEntry } from "@/features/ai-assistant/data/projectDirectory";
import { DESTINATIONS, type DestinationId } from "@/features/ai-assistant/navigation/destinations";
import {
  describeStaleContext,
  isSameContext,
  resolveDestination,
  type ReadyResolution,
  type ResolverEnv,
} from "@/features/ai-assistant/navigation/resolver";
import type { NavigationIntent } from "@/features/ai-assistant/types";
import { adminTestSession, leaderTestSession, studentTestSession, teacherTestSession } from "@/test/render";

const HOME: AiPageContext = { pageType: "myWork", displayLabel: "Bàn làm việc" };
const IN_PROJECT: AiPageContext = {
  pageType: "project",
  projectId: "p-1",
  projectName: "Thư viện",
  projectRole: "LEADER",
  displayLabel: "Dự án Thư viện",
};
const IN_COURSE: AiPageContext = { pageType: "teacherCourse", courseId: "c-1", courseName: "Lập trình web", displayLabel: "Lớp WEB101" };

const PROJECTS: ProjectDirectoryEntry[] = [
  { projectId: "p-1", name: "Thư viện", projectKey: "LIB", myRole: "LEADER" },
  { projectId: "p-2", name: "Cửa hàng", projectKey: "SHOP", myRole: "MEMBER" },
];
const COURSES: CourseDirectoryEntry[] = [
  { courseId: "c-1", name: "Lập trình web", courseCode: "WEB101", section: "A" },
  { courseId: "c-2", name: "Cơ sở dữ liệu", courseCode: "DB201", section: null },
];

function env(overrides: Partial<ResolverEnv> = {}): ResolverEnv {
  return {
    user: leaderTestSession.user,
    context: HOME,
    projects: { status: "ready", entries: PROJECTS },
    courses: { status: "ready", entries: COURSES },
    workEnabled: true,
    integrationsEnabled: true,
    aiAvailable: true,
    ...overrides,
  };
}

function intent(destinationId: DestinationId, rawParams: Record<string, string> = {}, focusTarget?: NavigationIntent["focusTarget"]) {
  return { destinationId, rawParams, focusTarget } satisfies NavigationIntent;
}

function ready(resolution: ReturnType<typeof resolveDestination>): ReadyResolution {
  if (resolution.status !== "ready") throw new Error(`Expected ready, got ${resolution.status}: ${resolution.message}`);
  return resolution;
}

describe("resolveDestination", () => {
  it("opens global destinations for the right accounts", () => {
    expect(ready(resolveDestination(intent("myWork"), env())).path).toBe("/my-work");
    expect(ready(resolveDestination(intent("projects"), env())).path).toBe("/projects");
    expect(ready(resolveDestination(intent("courses"), env({ user: studentTestSession.user }))).path).toBe("/courses");
    expect(ready(resolveDestination(intent("teacherCourses"), env({ user: teacherTestSession.user }))).path).toBe("/teacher/courses");
    expect(ready(resolveDestination(intent("adminUsers"), env({ user: adminTestSession.user }))).path).toBe("/admin/users");
  });

  it("refuses every destination when nobody is signed in", () => {
    for (const entry of DESTINATIONS) {
      const result = resolveDestination(intent(entry.id), env({ user: null, context: IN_PROJECT }));
      expect(result.status, entry.id).toBe("forbidden");
    }
  });

  it("keeps the teacher and admin areas closed to students", () => {
    const student = env({ user: studentTestSession.user, context: IN_COURSE });
    for (const id of [
      "teacherHome",
      "teacherCourses",
      "teacherCourseOverview",
      "teacherCourseStudents",
      "teacherCourseTeams",
      "teacherCourseOversight",
      "teacherCourseSettings",
      "adminUsers",
      "adminAuditLogs",
    ] as const) {
      const result = resolveDestination(intent(id), student);
      expect(result.status, id).toBe("forbidden");
    }
    expect(resolveDestination(intent("adminUsers"), env({ user: teacherTestSession.user })).status).toBe("forbidden");
  });

  it("keeps student-only pages closed to a teacher-only account", () => {
    expect(resolveDestination(intent("courses"), env({ user: teacherTestSession.user })).status).toBe("forbidden");
  });

  it("needs a project when none is open and none is named", () => {
    const result = resolveDestination(intent("projectBoard"), env());
    expect(result).toMatchObject({ status: "needs_context" });
  });

  it("uses the open project for 'this project' and for no reference", () => {
    const here = env({ context: IN_PROJECT });
    expect(ready(resolveDestination(intent("projectBoard"), here)).path).toBe("/projects/p-1/board");
    expect(ready(resolveDestination(intent("projectBacklog", { project: "current" }), here)).path).toBe("/projects/p-1/backlog");
  });

  it("finds a named project in the loaded list, never from the text itself", () => {
    const result = ready(resolveDestination(intent("projectBoard", { project: "cua hang" }), env()));
    expect(result.path).toBe("/projects/p-2/board");
    expect(result.pinned).toEqual({ projectId: "p-2" });
    expect(result.displayLabel).toBe("Bảng công việc dự án Cửa hàng");
    expect(resolveDestination(intent("projectBoard", { project: "khong ton tai" }), env()).status).toBe("not_found");
  });

  it("asks which project when names collide and pins the chosen id into each option", () => {
    const projects: ProjectDirectoryEntry[] = [
      { projectId: "p-1", name: "Thư viện", projectKey: "LIB", myRole: "LEADER" },
      { projectId: "p-9", name: "Thư viện", projectKey: "LIB2", myRole: "MEMBER" },
    ];
    const result = resolveDestination(intent("projectBoard", { project: "thu vien" }), env({ projects: { status: "ready", entries: projects } }));
    if (result.status !== "needs_selection") throw new Error(`Expected needs_selection, got ${result.status}`);
    expect(result.message).toBe("Có 2 dự án trùng tên. Bạn chọn giúp mình:");
    expect(result.options.map((option) => option.intent.rawParams.projectId)).toEqual(["p-1", "p-9"]);
    expect(ready(resolveDestination(result.options[1].intent, env({ projects: { status: "ready", entries: projects } }))).path).toBe(
      "/projects/p-9/board",
    );
  });

  it("says the list is loading instead of guessing while projects are not ready", () => {
    const result = resolveDestination(intent("projectBoard", { project: "thu vien" }), env({ projects: { status: "loading", entries: [] } }));
    expect(result.status).toBe("needs_context");
    expect(resolveDestination(intent("projectBoard", { project: "thu vien" }), env({ projects: { status: "error", entries: [] } })).status).toBe(
      "needs_context",
    );
  });

  it("skips directory entries without an id or a name", () => {
    const broken: ProjectDirectoryEntry[] = [{ projectId: "", name: "Thư viện" }, { projectId: "p-5", name: " " }];
    const result = resolveDestination(intent("projectBoard", { project: "thu vien" }), env({ projects: { status: "ready", entries: broken } }));
    expect(result.status).toBe("not_found");
  });

  it("accepts a pinned project id only when it is the open project or still in the list", () => {
    expect(ready(resolveDestination(intent("projectBoard", { projectId: "p-2" }), env())).path).toBe("/projects/p-2/board");
    expect(ready(resolveDestination(intent("projectBoard", { projectId: "p-1" }), env({ context: IN_PROJECT, projects: { status: "loading", entries: [] } }))).path).toBe(
      "/projects/p-1/board",
    );
    expect(resolveDestination(intent("projectBoard", { projectId: "p-404" }), env()).status).toBe("not_found");
    expect(resolveDestination(intent("projectBoard", { projectId: "../admin" }), env()).status).toBe("not_found");
  });

  it("lets only the project leader open project settings", () => {
    expect(ready(resolveDestination(intent("projectSettings"), env({ context: IN_PROJECT }))).path).toBe("/projects/p-1/settings");
    const member = { ...IN_PROJECT, projectRole: "MEMBER" } satisfies AiPageContext;
    expect(resolveDestination(intent("projectSettings"), env({ context: member })).status).toBe("forbidden");
    expect(resolveDestination(intent("projectSettings"), env({ context: { ...IN_PROJECT, projectRole: null } })).status).toBe("forbidden");
    expect(resolveDestination(intent("projectSettings", { project: "cua hang" }), env()).status).toBe("forbidden");
  });

  it("marks pages that the current build does not have as unavailable", () => {
    expect(resolveDestination(intent("projectInfo"), env({ context: IN_PROJECT, workEnabled: false })).status).toBe("unavailable");
    expect(resolveDestination(intent("projectCode"), env({ context: IN_PROJECT, integrationsEnabled: false })).status).toBe("unavailable");
    expect(ready(resolveDestination(intent("projectCode"), env({ context: IN_PROJECT }))).path).toBe("/projects/p-1/code");
  });

  it("limits focus targets: archive needs the leader and risk needs AI", () => {
    const here = env({ context: IN_PROJECT });
    expect(ready(resolveDestination(intent("projectInfo", {}, "project-members"), here)).focusTarget).toBe("project-members");
    expect(ready(resolveDestination(intent("projectInfo", {}, "project-archive"), here)).focusTarget).toBe("project-archive");
    const member = { ...IN_PROJECT, projectRole: "MEMBER" } satisfies AiPageContext;
    expect(resolveDestination(intent("projectInfo", {}, "project-archive"), env({ context: member })).status).toBe("forbidden");
    expect(resolveDestination(intent("projectInfo", {}, "project-risk"), env({ context: IN_PROJECT, aiAvailable: false })).status).toBe(
      "unavailable",
    );
  });

  it("builds an issue deep link from a validated key and encodes it", () => {
    const here = env({ context: IN_PROJECT });
    expect(ready(resolveDestination(intent("projectBoard", { issueKey: "UT-12" }), here)).path).toBe("/projects/p-1/board?issue=UT-12");
    expect(resolveDestination(intent("projectBoard", { issueKey: "ut-12&x=1" }), here).status).toBe("not_found");
    expect(resolveDestination(intent("projectBoard", { issueKey: "UT-1/../../admin" }), here).status).toBe("not_found");
  });

  it("encodes ids that contain characters with meaning in a path", () => {
    const odd: ProjectDirectoryEntry[] = [{ projectId: "a/b?c#d", name: "Lạ" }];
    const result = ready(resolveDestination(intent("projectBoard", { project: "la" }), env({ projects: { status: "ready", entries: odd } })));
    expect(result.path).toBe("/projects/a%2Fb%3Fc%23d/board");
  });

  it("opens only classes of the open page or the loaded list, and fails closed otherwise", () => {
    const teacher = env({ user: teacherTestSession.user, context: IN_COURSE });
    expect(ready(resolveDestination(intent("teacherCourseOverview", { course: "current" }), teacher)).path).toBe("/teacher/courses/c-1");
    expect(ready(resolveDestination(intent("teacherCourseSettings"), teacher)).path).toBe("/teacher/courses/c-1/settings");
    expect(ready(resolveDestination(intent("teacherCourseStudents", { course: "co so du lieu" }), env({ user: teacherTestSession.user }))).path).toBe(
      "/teacher/courses/c-2/students",
    );
    const loading = env({ user: teacherTestSession.user, courses: { status: "loading", entries: [] } });
    expect(resolveDestination(intent("teacherCourseOverview", { course: "web" }), loading).status).toBe("needs_context");
    expect(resolveDestination(intent("teacherCourseOverview"), env({ user: teacherTestSession.user })).status).toBe("needs_context");
    expect(resolveDestination(intent("teacherCourseOverview", { courseId: "c-404" }), env({ user: teacherTestSession.user })).status).toBe(
      "not_found",
    );
  });

  it("skips class entries that have no id", () => {
    const broken: CourseDirectoryEntry[] = [{ courseId: "", name: "Lập trình web", courseCode: "WEB101", section: null }];
    const result = resolveDestination(
      intent("teacherCourseOverview", { course: "lap trinh web" }),
      env({ user: teacherTestSession.user, courses: { status: "ready", entries: broken } }),
    );
    expect(result.status).toBe("not_found");
  });

  it("produces only safe internal paths for every destination", () => {
    const rich = env({ user: adminTestSession.user, context: IN_PROJECT });
    let ready = 0;
    for (const entry of DESTINATIONS) {
      const result = resolveDestination(intent(entry.id, { courseId: "c-1" }), { ...rich, user: { ...adminTestSession.user, roles: ["STUDENT", "TEACHER", "SYSTEM_ADMIN"] } });
      if (result.status !== "ready") continue;
      ready += 1;
      expect(result.path.startsWith("/"), entry.id).toBe(true);
      expect(result.path.startsWith("//"), entry.id).toBe(false);
      expect(result.path).not.toContain("\\");
    }
    expect(ready).toBeGreaterThan(10);
  });
});

describe("context comparison", () => {
  it("treats a change of page type, project or class as a different context", () => {
    expect(isSameContext(IN_PROJECT, { ...IN_PROJECT })).toBe(true);
    expect(isSameContext(IN_PROJECT, { ...IN_PROJECT, projectId: "p-2" })).toBe(false);
    expect(isSameContext(IN_PROJECT, HOME)).toBe(false);
    expect(isSameContext(IN_COURSE, { ...IN_COURSE, courseId: "c-2" })).toBe(false);
    expect(isSameContext(null, HOME)).toBe(false);
  });

  it("explains a stale result with the page the user is on now", () => {
    const target = ready(resolveDestination(intent("projectBoard"), env({ context: IN_PROJECT })));
    const message = describeStaleContext(target, HOME);
    expect(message).toContain("Bàn làm việc");
    expect(message).toContain("Bảng công việc dự án Thư viện");
  });
});
