import { describe, expect, it } from "vitest";

import type { CourseEnrollment } from "@/features/my-work/types";
import { createApiClient } from "@/lib/api/client";
import type { WorkProjectCard } from "@/lib/api/work/adapters";
import { attachProjects, loadMyWorkOverview, sprintHealth, toCourseSprint, toMyTaskFromDto } from "@/lib/api/work/myWork";
import { server } from "@/mocks/server";
import { buildClass, buildCourse, buildMyGroupDto, classroomHandlers } from "@/test/classroomHandlers";
import {
  buildMyTaskDto,
  buildProject,
  buildProjectMember,
  workHandlers,
} from "@/test/workHandlers";
import { buildMyOverviewProject } from "@/test/workHandlers.me";

const NOW = new Date("2026-10-20T08:00:00");
const client = createApiClient({ baseUrl: "http://localhost", getAccessToken: () => "token", onUnauthorized: () => undefined });

const enrollment = (overrides: Partial<CourseEnrollment> = {}): CourseEnrollment => ({
  courseId: "class-1",
  courseCode: "SE100",
  courseName: "Lớp A",
  semester: "HK1 2026–2027",
  teamFormation: { mode: "self-select", registrationDeadline: null },
  projectId: null,
  membership: { status: "assigned", teamId: "group-1", teamName: "Nhóm 1", role: "member" },
  ...overrides,
});

const card = (overrides: Partial<WorkProjectCard> = {}): WorkProjectCard => ({
  projectId: "project-1",
  identifier: "NEXUS",
  name: "Nexus",
  archived: false,
  classId: "class-1",
  classCode: "SE100.A",
  className: "Lớp A",
  courseCode: "SE100",
  groupId: "group-1",
  groupName: "Nhóm 1",
  myRole: "MEMBER",
  repository: null,
  createdAt: "2026-09-01T00:00:00Z",
  ...overrides,
});

describe("sprintHealth", () => {
  it("is late once the deadline passed unfinished, at risk when well behind the clock, otherwise on track", () => {
    expect(sprintHealth(50, "2026-10-01", "2026-10-10", NOW)).toBe("late");
    expect(sprintHealth(100, "2026-10-01", "2026-10-10", NOW)).toBe("on-track");
    expect(sprintHealth(10, "2026-10-10", "2026-10-30", NOW)).toBe("at-risk"); // 50% of time gone, 10% done
    expect(sprintHealth(45, "2026-10-10", "2026-10-30", NOW)).toBe("on-track");
  });

  it("assumes on track when dates are missing", () => {
    expect(sprintHealth(0, "2026-10-10", null, NOW)).toBe("on-track");
    expect(sprintHealth(0, null, "2026-10-30", NOW)).toBe("on-track");
  });
});

describe("toMyTaskFromDto", () => {
  it("maps state group to status, URGENT to high, and a date-only due to the end of that day", () => {
    const task = toMyTaskFromDto(buildMyTaskDto({ priority: "URGENT", due_date: "2026-10-25", state: { id: "s1", name: "In Progress", color: "#0ea5e9", group: "STARTED" } }));
    expect(task).toMatchObject({ priority: "high", status: "in-progress", dueAt: "2026-10-25T23:59:00", projectName: "Hệ thống Nexus" });
  });

  it("keeps a missing due date as null and skips subtasks (parent_id set)", () => {
    expect(toMyTaskFromDto(buildMyTaskDto({ due_date: null }))?.dueAt).toBeNull();
    expect(toMyTaskFromDto(buildMyTaskDto({ parent_id: "parent-1" }))).toBeNull();
  });
});

describe("attachProjects", () => {
  it("links the first live project of the class and ignores archived ones", () => {
    const linked = attachProjects(
      [enrollment(), enrollment({ courseId: "class-2" })],
      [card({ projectId: "old", archived: true }), card({ projectId: "live" })],
    );
    expect(linked.map((row) => row.projectId)).toEqual(["live", null]);
  });
});

describe("toCourseSprint", () => {
  it("takes points from the project progress and derives health", () => {
    const project = buildMyOverviewProject(
      buildProject({ id: "project-1", class_id: "class-1" }),
      buildProjectMember({ role: "MEMBER" }),
      { id: "s1", name: "Sprint 2", start_date: "2026-10-01", end_date: "2026-10-30" },
    );
    project.progress.completed_estimate_points = 8;
    project.progress.known_estimate_points = 20;
    project.progress.completion_percent = 40;
    const sprint = toCourseSprint(project, project.active_sprint!, enrollment(), NOW);
    expect(sprint).toMatchObject({ sprintName: "Sprint 2", completedPoints: 8, totalPoints: 20, teamName: "Nhóm 1", role: "member", deadline: "2026-10-30T23:59:00", instructorName: "" });
  });
});

describe("loadMyWorkOverview", () => {
  it("gathers tasks from /me/tasks/ and overview from /me/overview/", async () => {
    server.use(
      ...workHandlers({
        projects: [buildProject({ id: "project-1", class_id: "class-1" })],
        members: { "project-1": [buildProjectMember({ user_id: "u1", role: "MEMBER" })] },
        meTasks: [
          buildMyTaskDto({ id: "t1", due_date: "2026-10-25" }),
          buildMyTaskDto({ id: "t2", parent_id: "t1" }),  // subtask — should be filtered
        ],
      }),
      ...classroomHandlers({
        classes: [buildClass({ id: "class-1", course: "course-1" })],
        courses: [buildCourse({ id: "course-1" })],
        myGroup: { "class-1": buildMyGroupDto({ id: "group-1", class_section: "class-1" }) },
      }),
    );
    const overview = await loadMyWorkOverview(client, "u1", [enrollment()], NOW);
    // t2 is a subtask (parent_id set) and must be filtered
    expect(overview.tasks.map((t) => t.id)).toEqual(["t1"]);
    expect(overview.partial).toBe(false);
    // openPullRequests is null (BE-10 pending)
    expect(overview.summary.openPullRequests).toBeNull();
  });

  it("uses task_counts from overview for dueToday and overdue", async () => {
    server.use(
      ...workHandlers({
        projects: [buildProject({ id: "project-1", class_id: "class-1" })],
        members: { "project-1": [buildProjectMember({ user_id: "u1" })] },
        meOverride: {
          business_date: "2026-10-20",
          formula_version: "v1",
          task_counts: { total_open: 5, overdue: 2, due_today: 1, due_this_week: 3, no_due: 1, blocked: 0 },
          projects: [],
          upcoming_tasks: [],
        },
        meTasks: [],
      }),
      ...classroomHandlers({ classes: [], courses: [] }),
    );
    const overview = await loadMyWorkOverview(client, "u1", [], NOW);
    expect(overview.summary.dueToday).toBe(1);
    expect(overview.summary.overdue).toBe(2);
  });
});
