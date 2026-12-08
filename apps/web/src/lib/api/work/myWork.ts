import { listSemesters } from "@/features/courses/lib/courseList";
import { statusForGroup } from "@/features/projects/issueMeta";
import type { CourseEnrollment, CourseSprint, MyTask, MyWorkOverview, SprintHealth } from "@/features/my-work/types";
import type { ApiClient } from "@/lib/api/client";
import type { WorkProjectCard } from "@/lib/api/work/adapters";
import type { ActiveSprintBriefDto, MyOverviewProjectDto, MyTaskDto } from "@/lib/api/work/dto";
import { getMyOverview, listMyTasks } from "@/lib/api/work/endpoints";

/** Dự án đầu tiên chưa lưu trữ của mỗi lớp được gắn vào môn tương ứng (để Sidebar mở thẳng dự án). */
export function attachProjects(
  enrollments: readonly CourseEnrollment[],
  cards: readonly WorkProjectCard[],
): CourseEnrollment[] {
  return enrollments.map((enrollment) => {
    const card = cards.find((candidate) => !candidate.archived && candidate.classId === enrollment.courseId);
    return card ? { ...enrollment, projectId: card.projectId } : enrollment;
  });
}

/** `due_date` chỉ có ngày: coi hạn là hết ngày đó (giờ địa phương) để task không "quá hạn" từ 0 giờ. */
function dueAtOf(dueDate: string | null): string | null {
  return dueDate ? `${dueDate}T23:59:00` : null;
}

/** Ánh xạ task từ `/me/tasks/`. `null` cho SUBTASK (parent_id có giá trị). */
export function toMyTaskFromDto(dto: MyTaskDto): MyTask | null {
  if (dto.parent_id !== null) return null;
  return {
    id: dto.id,
    issueKey: dto.code,
    title: dto.title,
    courseId: dto.project.classroom_class_id ?? "",
    courseCode: dto.project.identifier,
    projectName: dto.project.name,
    projectId: dto.project.id,
    priority: dto.priority === "LOW" ? "low" : dto.priority === "MEDIUM" ? "medium" : "high",
    status: statusForGroup(dto.state.group),
    dueAt: dueAtOf(dto.due_date),
  };
}

/**
 * Sức khỏe sprint ước lượng từ thời gian đã trôi so với khối lượng đã xong:
 * quá hạn mà chưa xong → trễ; chậm hơn thời gian trôi trên 20 điểm % → rủi ro.
 */
export function sprintHealth(percent: number, startDate: string | null, endDate: string | null, now: Date): SprintHealth {
  if (!endDate) return "on-track";
  const end = new Date(`${endDate}T23:59:59`).getTime();
  if (now.getTime() > end && percent < 100) return "late";
  if (!startDate) return "on-track";
  const start = new Date(`${startDate}T00:00:00`).getTime();
  const span = end - start;
  if (span <= 0) return "on-track";
  const elapsed = Math.min(1, Math.max(0, (now.getTime() - start) / span)) * 100;
  return percent < elapsed - 20 ? "at-risk" : "on-track";
}

export function toCourseSprint(
  project: MyOverviewProjectDto,
  sprint: ActiveSprintBriefDto,
  enrollment: CourseEnrollment | undefined,
  now: Date,
): CourseSprint {
  const membership = enrollment?.membership;
  const assigned = membership?.status === "assigned" ? membership : null;
  return {
    courseId: project.classroom_class_id ?? "",
    courseCode: project.identifier,
    courseName: enrollment?.courseName ?? "",
    semester: enrollment?.semester ?? "",
    projectName: project.name,
    projectId: project.id,
    teamId: assigned?.teamId ?? project.classroom_group_id,
    teamName: assigned?.teamName ?? "",
    role: assigned?.role ?? (project.my_role === "LEADER" ? "leader" : "member"),
    sprintName: sprint.name,
    completedPoints: project.progress.completed_estimate_points,
    totalPoints: project.progress.known_estimate_points,
    deadline: sprint.end_date ? `${sprint.end_date}T23:59:00` : "",
    health: sprintHealth(project.progress.completion_percent ?? 0, sprint.start_date, sprint.end_date, now),
    // Work không cấp tên giảng viên.
    instructorName: "",
  };
}

/**
 * Tải tổng quan cá nhân từ `/me/overview/` và `/me/tasks/`.
 * `enrollments` vẫn truyền từ Classroom để gắn `courseId` vào dự án và tính semester.
 */
export async function loadMyWorkOverview(
  client: ApiClient,
  _userId: string,
  enrollments: readonly CourseEnrollment[],
  now: Date = new Date(),
): Promise<MyWorkOverview> {
  const [overview, rawTasks] = await Promise.all([getMyOverview(client), listMyTasks(client)]);

  const tasks = rawTasks
    .map(toMyTaskFromDto)
    .filter((t): t is MyTask => t !== null);

  const byCourse = new Map(enrollments.map((e) => [e.courseId, e] as const));
  const byGroupId = new Map<string, CourseEnrollment>();
  for (const e of enrollments) {
    if (e.membership.status === "assigned") byGroupId.set(e.membership.teamId, e);
  }

  const sprints = overview.projects.flatMap((proj) => {
    if (!proj.active_sprint) return [];
    const enrollmentForProj = byCourse.get(proj.classroom_class_id ?? "") ?? byGroupId.get(proj.classroom_group_id);
    return [toCourseSprint(proj, proj.active_sprint, enrollmentForProj, now)];
  });

  // Các dự án ứng với lớp học (classroom_class_id có trong enrollments)
  const projectCards: WorkProjectCard[] = overview.projects
    .filter((proj) => proj.classroom_class_id !== null)
    .map((proj) => ({
      projectId: proj.id,
      identifier: proj.identifier,
      name: proj.name,
      archived: false,
      classId: proj.classroom_class_id ?? null,
      classCode: "",
      className: byCourse.get(proj.classroom_class_id ?? "")?.courseName ?? "",
      courseCode: proj.identifier,
      groupId: proj.classroom_group_id,
      groupName: "",
      myRole: proj.my_role,
      repository: null,
      createdAt: "",
    }));

  const enhancedEnrollments = attachProjects(enrollments, projectCards);

  const percents = overview.projects.flatMap((proj) =>
    proj.active_sprint && proj.progress.completion_percent !== null
      ? [proj.progress.completion_percent]
      : [],
  );

  return {
    semester: listSemesters(enhancedEnrollments)[0] ?? "",
    refreshedAt: now.toISOString(),
    enrollments: enhancedEnrollments,
    tasks,
    sprints,
    summary: {
      dueToday: overview.task_counts.due_today,
      overdue: overview.task_counts.overdue,
      // openPullRequests không có trong API (BE-10): ẩn ô chỉ số này ở UI.
      openPullRequests: null,
      sprintProgressPercent:
        percents.length === 0 ? 0 : Math.round(percents.reduce((a, b) => a + b, 0) / percents.length),
    },
    partial: false,
  };
}
