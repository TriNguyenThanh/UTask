import { http, HttpResponse, type HttpHandler } from "msw";

import type {
  ActiveSprintBriefDto,
  MyOverviewDto,
  MyOverviewProjectDto,
  MyOverviewTaskCountsDto,
  MyTaskDto,
  MyTaskProjectDto,
  MyTaskStateDto,
  ProjectDto,
  ProjectMemberDto,
} from "@/lib/api/work/dto";
import type { BaseWorkFixture } from "@/test/workHandlers.shared";

export interface MeFixture extends BaseWorkFixture {
  /**
   * Dự án và thành viên dùng để tạo tự động `MyOverview`.
   * Nếu không set `meOverride` thì handler tự suy từ đây.
   */
  projects: ProjectDto[];
  members?: Record<string, ProjectMemberDto[]>;
  /** Ghi đè toàn bộ response `/me/overview/`; bỏ qua khi không set. */
  meOverride?: MyOverviewDto;
  /** Tasks trả bởi `/me/tasks/`. Mặc định rỗng. */
  meTasks?: MyTaskDto[];
}

export function buildMeTaskState(overrides: Partial<MyTaskStateDto> = {}): MyTaskStateDto {
  return { id: "state-1", name: "In Progress", color: "#0ea5e9", group: "STARTED", ...overrides };
}

export function buildMeTaskProject(overrides: Partial<MyTaskProjectDto> = {}): MyTaskProjectDto {
  return {
    id: "project-1",
    identifier: "NEXUS",
    name: "Hệ thống Nexus",
    classroom_class_id: "class-1",
    classroom_group_id: "group-1",
    ...overrides,
  };
}

export function buildMyTaskDto(overrides: Partial<MyTaskDto> = {}): MyTaskDto {
  return {
    id: "task-1",
    code: "NEXUS-1",
    title: "Task mặc định",
    type: "TASK",
    priority: "MEDIUM",
    story_points: null,
    due_date: null,
    is_blocked: false,
    blocked_reason: null,
    parent_id: null,
    epic_id: null,
    version: 1,
    created_at: "2026-10-01T00:00:00Z",
    updated_at: "2026-10-01T00:00:00Z",
    completed_at: null,
    project: buildMeTaskProject(),
    state: buildMeTaskState(),
    sprint: null,
    labels: [],
    ...overrides,
  };
}

export function buildMyOverviewProject(project: ProjectDto, member: ProjectMemberDto | undefined, sprint?: ActiveSprintBriefDto): MyOverviewProjectDto {
  return {
    id: project.id,
    identifier: project.identifier,
    name: project.name,
    classroom_class_id: project.class_id,
    classroom_group_id: project.classroom_group_id,
    my_role: member?.role ?? "MEMBER",
    last_activity_at: null,
    active_sprint: sprint ?? null,
    progress: {
      work_item_count: 0,
      completed_work_item_count: 0,
      completion_percent: null,
      overdue_task_count: 0,
      blocked_task_count: 0,
      known_estimate_points: 0,
      completed_estimate_points: 0,
    },
  };
}

function buildDefaultOverview(fixture: MeFixture, userId: string): MyOverviewDto {
  const projects = fixture.projects
    .filter((p) => !p.archived_at)
    .map((p) => buildMyOverviewProject(p, fixture.members?.[p.id]?.find((m) => m.user_id === userId)));

  const counts: MyOverviewTaskCountsDto = {
    total_open: 0,
    overdue: 0,
    due_today: 0,
    due_this_week: 0,
    no_due: 0,
    blocked: 0,
  };

  return {
    business_date: "2026-10-20",
    formula_version: "v1",
    task_counts: counts,
    projects,
    upcoming_tasks: [],
  };
}

export function meHandlers(fixture: MeFixture, userId = "user-1"): HttpHandler[] {
  return [
    http.get("/api/work/me/overview/", () => {
      const data = fixture.meOverride ?? buildDefaultOverview(fixture, userId);
      return HttpResponse.json({ success: true, message: "OK", data, meta: null, error: null });
    }),
    http.get("/api/work/me/tasks/", ({ request }) => {
      const url = new URL(request.url);
      const cursor = Number(url.searchParams.get("cursor") ?? 0);
      const pageSize = Number(url.searchParams.get("page_size") ?? 100);
      const tasks = fixture.meTasks ?? [];
      const page = tasks.slice(cursor, cursor + pageSize);
      const hasNext = cursor + pageSize < tasks.length;
      return HttpResponse.json({
        success: true,
        message: "OK",
        data: page,
        meta: {
          pagination: {
            total_count: tasks.length,
            page_size: pageSize,
            next_cursor: hasNext ? String(cursor + pageSize) : null,
            prev_cursor: null,
            has_next: hasNext,
          },
        },
        error: null,
      });
    }),
  ];
}
