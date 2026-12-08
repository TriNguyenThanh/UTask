import { useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import {
  fetchRoster,
  loadTeacherCourse,
  loadTeacherCourses,
  toTeacherStudents,
  toTeacherTeams,
} from "@/lib/api/classroom/teacherLoaders";
import { isRealService } from "@/lib/config/services";
import {
  teacherCourseRequest,
  teacherCoursesRequest,
  teacherOversightRequest,
  teacherStudentsRequest,
  teacherTeamRequest,
  teacherTeamsRequest,
} from "@/lib/api/teacherFlow";
import type { OversightView, TeacherOversightRow, TeacherSignal, TeacherSignalCategory, TeacherTeamProgress } from "@/lib/api/teacherFlow";
import { getTeacherOversight } from "@/lib/api/work/endpoints.teacher";
import type { OversightProjectDto, OversightSignalDto } from "@/lib/api/work/endpoints.teacher";
import { loadGroupProjects } from "@/lib/api/work/loaders";
import type { ProjectDto } from "@/lib/api/work/dto";

/**
 * Teacher cache keys are scoped by the signed-in user AND the class, so one
 * account's data can never be served to another from the cache, and a class
 * the user lost access to can be dropped by prefix. Logout and sign-in also
 * clear the whole cache (AuthProvider); the scoping is the second layer.
 */
export const teacherKeys = {
  all: (userId: string) => ["teacher", userId] as const,
  courses: (userId: string) => [...teacherKeys.all(userId), "courses"] as const,
  course: (userId: string, courseId: string) =>
    [...teacherKeys.courses(userId), courseId] as const,
  students: (userId: string, courseId: string) =>
    [...teacherKeys.course(userId, courseId), "students"] as const,
  teams: (userId: string, courseId: string) =>
    [...teacherKeys.course(userId, courseId), "teams"] as const,
  team: (userId: string, courseId: string, teamId: string) =>
    [...teacherKeys.course(userId, courseId), "teams", teamId] as const,
  /** Dữ liệu thô của lớp thật, dùng chung cho tổng quan, sinh viên và nhóm. */
  roster: (userId: string, courseId: string) =>
    [...teacherKeys.course(userId, courseId), "roster"] as const,
  oversight: (userId: string, courseId: string) =>
    [...teacherKeys.course(userId, courseId), "oversight"] as const,
};

function useTeacherUserId(): string | null {
  return useAuth().user?.id ?? null;
}

export function useTeacherCourses() {
  const client = useApiClient();
  const userId = useTeacherUserId();
  return useQuery({
    queryKey: teacherKeys.courses(userId ?? "anonymous"),
    queryFn: () =>
      isRealService("classroom") ? loadTeacherCourses(client) : teacherCoursesRequest(client),
    enabled: userId !== null,
  });
}

export function useTeacherCourse(courseId: string) {
  const client = useApiClient();
  const queryClient = useQueryClient();
  const userId = useTeacherUserId();
  return useQuery({
    queryKey: teacherKeys.course(userId ?? "anonymous", courseId),
    queryFn: () =>
      isRealService("classroom")
        ? loadTeacherCourse(queryClient, client, teacherKeys.roster(userId ?? "anonymous", courseId), courseId)
        : teacherCourseRequest(client, courseId),
    enabled: userId !== null,
  });
}

export function useTeacherStudents(courseId: string) {
  const client = useApiClient();
  const queryClient = useQueryClient();
  const userId = useTeacherUserId();
  return useQuery({
    queryKey: teacherKeys.students(userId ?? "anonymous", courseId),
    queryFn: async () =>
      isRealService("classroom")
        ? {
            students: toTeacherStudents(
              await fetchRoster(queryClient, client, teacherKeys.roster(userId ?? "anonymous", courseId), courseId),
            ),
          }
        : teacherStudentsRequest(client, courseId),
    enabled: userId !== null,
  });
}

export function useTeacherTeams(courseId: string) {
  const client = useApiClient();
  const queryClient = useQueryClient();
  const userId = useTeacherUserId();
  return useQuery({
    queryKey: teacherKeys.teams(userId ?? "anonymous", courseId),
    queryFn: async () => {
      if (!isRealService("classroom")) return teacherTeamsRequest(client, courseId);
      const roster = await fetchRoster(queryClient, client, teacherKeys.roster(userId ?? "anonymous", courseId), courseId);
      let projectsByGroup: Map<string, ProjectDto[]> | undefined;
      if (isRealService("work")) {
        try {
          const gp = await loadGroupProjects(client);
          if (!gp.partial) projectsByGroup = gp.byGroup;
        } catch {
          // Work unavailable: teams still render, project field stays null.
        }
      }
      return { teams: toTeacherTeams(roster, projectsByGroup) };
    },
    enabled: userId !== null,
  });
}

const SIGNAL_CODE_MAP: Record<string, TeacherSignal["code"]> = {
  OVERDUE_TASKS: "overdue-tasks",
  BLOCKED_TASKS: "blocked-tasks",
  NO_RECENT_ACTIVITY: "stale-activity",
  BEHIND_SPRINT_SCHEDULE: "behind-sprint-schedule",
};

const SIGNAL_CATEGORY_MAP: Record<string, TeacherSignalCategory> = {
  OVERDUE_TASKS: "stale-data",
  BLOCKED_TASKS: "structure",
  NO_RECENT_ACTIVITY: "stale-data",
  BEHIND_SPRINT_SCHEDULE: "stale-data",
};

function adaptSignal(dto: OversightSignalDto): TeacherSignal {
  return {
    code: SIGNAL_CODE_MAP[dto.code] ?? "no-progress-data",
    label: dto.message,
    category: SIGNAL_CATEGORY_MAP[dto.code] ?? "stale-data",
    at: null,
    source: null,
  };
}

function adaptOversightProject(project: OversightProjectDto): TeacherOversightRow {
  const { progress } = project;
  let teamProgress: TeacherTeamProgress | null = null;
  if (project.active_sprint !== null && project.active_sprint.total_tasks > 0) {
    teamProgress = {
      percent: Math.round((project.active_sprint.completed_tasks / project.active_sprint.total_tasks) * 100),
      basis: "sprint-points",
    };
  } else if (progress.completion_rate !== null) {
    teamProgress = { percent: Math.round(progress.completion_rate), basis: "issues" };
  }
  return {
    teamId: project.classroom_group_id,
    name: project.name,
    project: { projectId: project.project_id, key: project.identifier, name: project.name },
    memberCount: 0,
    progress: teamProgress,
    issues: progress.total_tasks > 0 ? { done: progress.completed_tasks, total: progress.total_tasks } : null,
    sprint: project.active_sprint?.end_date
      ? { name: project.active_sprint.name, endsAt: project.active_sprint.end_date }
      : null,
    lastActivity: project.last_activity_at ? { at: project.last_activity_at, kind: "issue-updated" } : null,
    signals: project.signals.map(adaptSignal),
  };
}


export function useTeacherOversight(courseId: string) {
  const client = useApiClient();
  const userId = useTeacherUserId();
  return useQuery<OversightView>({
    queryKey: teacherKeys.oversight(userId ?? "anonymous", courseId),
    queryFn: async () => {
      if (isRealService("work")) {
        const dto = await getTeacherOversight(client, courseId);
        return {
          teams: dto.projects.map(adaptOversightProject),
          staleAfterDays: dto.summary.inactive_days,
          asOf: dto.summary.business_date,
        };
      }
      return teacherOversightRequest(client, courseId);
    },
    enabled: userId !== null,
  });
}

export function useTeacherTeam(courseId: string, teamId: string) {
  const client = useApiClient();
  const userId = useTeacherUserId();
  return useQuery({
    queryKey: teacherKeys.team(userId ?? "anonymous", courseId, teamId),
    queryFn: () => teacherTeamRequest(client, courseId, teamId),
    enabled: userId !== null,
  });
}
