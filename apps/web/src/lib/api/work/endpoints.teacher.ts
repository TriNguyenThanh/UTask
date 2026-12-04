import type { ApiClient } from "@/lib/api/client";
import { ROOT } from "@/lib/api/work/endpoints.shared";

/** Tín hiệu rủi ro của dự án; mã lấy từ `CodeEnum` trong hợp đồng. */
export type OversightSignalCode =
  | "OVERDUE_TASKS"
  | "BLOCKED_TASKS"
  | "NO_RECENT_ACTIVITY"
  | "BEHIND_SPRINT_SCHEDULE";

export type OversightSignalSeverity = "HIGH" | "MEDIUM" | "LOW";

export interface OversightSignalDto {
  code: OversightSignalCode;
  severity: OversightSignalSeverity;
  message: string;
}

export interface OversightProgressDto {
  total_tasks: number;
  completed_tasks: number;
  completion_rate: number | null;
  total_points: number;
  completed_points: number;
}

export interface OversightActiveSprintDto {
  id: string;
  name: string;
  start_date: string | null;
  end_date: string | null;
  total_tasks: number;
  completed_tasks: number;
}

export interface OversightProjectDto {
  project_id: string;
  identifier: string;
  name: string;
  classroom_class_id: string | null;
  classroom_group_id: string;
  archived_at: string | null;
  progress: OversightProgressDto;
  overdue_count: number;
  blocked_count: number;
  unassigned_count: number;
  last_activity_at: string | null;
  active_sprint: OversightActiveSprintDto | null;
  signals: OversightSignalDto[];
}

export interface OversightSummaryDto {
  formula_version: string;
  business_date: string;
  inactive_days: number;
  total_projects: number;
  projects_with_signals: number;
  total_overdue_tasks: number;
  total_blocked_tasks: number;
  inactive_projects: number;
  average_completion_rate: number | null;
}

export interface TeacherOversightDto {
  summary: OversightSummaryDto;
  projects: OversightProjectDto[];
}

/** Giám sát tiến độ nhóm theo lớp. `inactiveDays` mặc định 7 theo hợp đồng. */
export async function getTeacherOversight(
  client: ApiClient,
  classId: string,
  inactiveDays = 7,
): Promise<TeacherOversightDto> {
  const params = new URLSearchParams({ class_id: classId, inactive_days: String(inactiveDays) });
  const { data } = await client.requestEnvelope<TeacherOversightDto>(
    `${ROOT}/teacher/oversight/projects/?${params.toString()}`,
  );
  return data;
}
