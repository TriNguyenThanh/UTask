import type { ApiClient } from "@/lib/api/client";

/**
 * Teacher read models. The /teacher/* paths below are demo-only (MSW) and are
 * NOT an agreed backend contract: the Classroom and Project services have not
 * published one yet. Keep this file as the single place that knows them so a
 * real contract only changes the wrappers.
 */
const TEACHER_ROOT = "/api/work/api/v1/teacher";

/** What happened and when; never a bare timestamp. */
export interface TeacherActivity {
  at: string;
  kind: "issue-updated";
}

/**
 * Overdue = has a deadline, is not done and the deadline is before `asOf`.
 * `withDueDate` is the denominator. Always read with it: a project where no
 * issue has a deadline is "no data", represented by null, never by 0.
 */
export interface TeacherOverdue {
  overdue: number;
  withDueDate: number;
}

export interface TeacherCourseSummary {
  courseId: string;
  /** Subject code. Several classes can share it; use `courseId` as the key. */
  courseCode: string;
  /** Distinguishes classes of the same subject; null when the code is unique. */
  section: string | null;
  name: string;
  term: string;
  studentCount: number;
  /** Null when the source cannot tell (real Classroom list: needs every group's members). */
  studentsWithoutTeam: number | null;
  teamCount: number;
  /** Null when no source knows (project data belongs to Work). */
  teamsWithoutProject: number | null;
  /** Teams with at least one rule-based signal (see TeacherSignal). Null when no source computes signals. */
  teamsWithSignals: number | null;
  /** Summed over the class's teams; null when no issue in the class has a deadline. */
  overdue: (TeacherOverdue & { asOf: string }) | null;
  /** Null when no team has recorded activity. */
  lastActivity: TeacherActivity | null;
}

/**
 * What only the real Classroom service has: the version every class command
 * must echo, and the state those commands change. Absent in demo (MSW) data.
 */
export interface TeacherClassroomMeta {
  version: number;
  /** Class code (`Class.code`, unique per class). */
  code: string;
  status: "OPEN" | "CLOSED" | "ARCHIVED";
  groupingPhase: "FORMING" | "LOCKED";
  groupingLockedAt: string | null;
  /** ISO 8601; the raw join code is never readable again, only when it expires. */
  joinCodeExpiresAt: string | null;
  startsOn: string;
  endsOn: string;
}

export interface TeacherCourseDetail extends TeacherCourseSummary {
  classroom?: TeacherClassroomMeta;
  instructors: { userId: string; name: string; isOwner: boolean }[];
  /** Null when the class has no join code. */
  joinCode: string | null;
  teamSize: { min: number; max: number };
}

export interface TeacherStudent {
  userId: string;
  studentCode: string;
  name: string;
  email: string;
  /** Team inside THIS class only. */
  team: { teamId: string; name: string; role: "leader" | "member" } | null;
  /** Set when the student asked to join a team and is awaiting approval. */
  pendingTeam: { teamId: string; name: string } | null;
  /** Only from the real Classroom service: the id the exit command needs. */
  enrollmentId?: string;
}

export interface TeacherTeamProgress {
  percent: number;
  /** What the percentage counts, so the UI can say so. */
  basis: "sprint-points" | "issues";
}

export interface TeacherTeamMember {
  userId: string;
  name: string;
  studentCode: string;
  role: "leader" | "member";
}

export interface TeacherTeam {
  teamId: string;
  name: string;
  leaders: { userId: string; name: string }[];
  members: TeacherTeamMember[];
  memberCount: number;
  /** Only from the real Classroom service: `Group.source_version` the leader command needs. */
  version?: number;
  maxMembers: number;
  project: { projectId: string; key: string; name: string } | null;
  /** Null when there is nothing to measure yet (not zero percent). */
  progress: TeacherTeamProgress | null;
  lastActivity: TeacherActivity | null;
}

/** A class from the real Classroom service: carries the version and state its commands need. */
export type ClassroomCourseDetail = TeacherCourseDetail & { classroom: TeacherClassroomMeta };

/**
 * A fact worth the teacher's attention, stated with its cause. Signals come
 * from fixed rules over project data (not from AI) and never become a grade.
 */
export type TeacherSignalCategory =
  | "no-data" // the source has nothing to measure
  | "stale-data" // there is data but it is old
  | "connection" // GitHub sync is broken or not connected
  | "unmapped" // the team/project is not mapped to a project or repository
  | "structure"; // team composition

export interface TeacherSignal {
  code:
    | "no-project"
    | "no-progress-data"
    | "no-activity"
    | "stale-activity"
    | "below-min-size"
    | "github-unmapped"
    | "github-sync-problem"
    // Real Work API signal codes (CodeEnum từ work-service.yaml):
    | "overdue-tasks"
    | "blocked-tasks"
    | "behind-sprint-schedule";
  label: string;
  category: TeacherSignalCategory;
  /** When the evidence happened (e.g. last issue update); null when the source gives no time. */
  at: string | null;
  /** Where the underlying data can be seen, as an app path; null when there is no page for it. */
  source: { label: string; path: string } | null;
}

export interface TeacherOversightRow {
  teamId: string;
  name: string;
  project: { projectId: string; key: string; name: string } | null;
  memberCount: number;
  progress: TeacherTeamProgress | null;
  /** Null when the project has no issues. */
  issues: { done: number; total: number } | null;
  /** Active sprint of the project, if any. */
  sprint: { name: string; endsAt: string } | null;
  lastActivity: TeacherActivity | null;
  signals: TeacherSignal[];
}

/**
 * Dữ liệu giám sát đã chuẩn hóa; dùng chung cho demo (MSW) và chế độ thật (Work API).
 * `staleAfterDays`: ngưỡng ngày không hoạt động đã dùng để tính tín hiệu.
 */
export interface OversightView {
  teams: TeacherOversightRow[];
  staleAfterDays: number;
  asOf: string;
}

export type TeacherIssueStatus = "todo" | "in-progress" | "review" | "done";

/**
 * Team dashboard (T08). Every field says where it comes from; a field with no
 * source is null, never zero.
 */
export interface TeacherTeamDetail {
  team: { teamId: string; name: string; courseId: string };
  members: TeacherTeamMember[];
  maxMembers: number;
  project: { projectId: string; key: string; name: string } | null;
  progress: TeacherTeamProgress | null;
  /** Issues of the project by status; null when the project has no issues. */
  issues: { total: number; byStatus: Record<TeacherIssueStatus, number> } | null;
  /** Active Sprint with the points its progress is computed from. */
  sprint: {
    name: string;
    endsAt: string;
    completedPoints: number;
    totalPoints: number;
  } | null;
  /**
   * Overdue = has a deadline, is not done and the deadline is before the
   * reference time. `withDueDate` is the denominator. Null when no issue has
   * a deadline: "no data", not "none overdue".
   */
  overdue: TeacherOverdue | null;
  /** Reference time the overdue count was computed at (fixed demo clock). */
  asOf: string;
  lastActivity: TeacherActivity | null;
  signals: TeacherSignal[];
}

export function teacherCoursesRequest(client: ApiClient) {
  return client.request<{ courses: TeacherCourseSummary[] }>(`${TEACHER_ROOT}/courses`);
}

export function teacherCourseRequest(client: ApiClient, courseId: string) {
  return client.request<TeacherCourseDetail>(
    `${TEACHER_ROOT}/courses/${encodeURIComponent(courseId)}`,
  );
}

export function teacherStudentsRequest(client: ApiClient, courseId: string) {
  return client.request<{ students: TeacherStudent[] }>(
    `${TEACHER_ROOT}/courses/${encodeURIComponent(courseId)}/students`,
  );
}

export function teacherTeamsRequest(client: ApiClient, courseId: string) {
  return client.request<{ teams: TeacherTeam[] }>(
    `${TEACHER_ROOT}/courses/${encodeURIComponent(courseId)}/teams`,
  );
}

export function teacherOversightRequest(client: ApiClient, courseId: string) {
  return client.request<{ teams: TeacherOversightRow[]; staleAfterDays: number; asOf: string }>(
    `${TEACHER_ROOT}/courses/${encodeURIComponent(courseId)}/oversight`,
  );
}

export function teacherTeamRequest(client: ApiClient, courseId: string, teamId: string) {
  return client.request<TeacherTeamDetail>(
    `${TEACHER_ROOT}/courses/${encodeURIComponent(courseId)}/teams/${encodeURIComponent(teamId)}`,
  );
}
