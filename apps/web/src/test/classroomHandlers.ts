/**
 * Handler Classroom chỉ dùng trong test: không đăng ký ở runtime. Mô phỏng hợp
 * đồng thật (envelope, phân trang theo cursor, 404 khi không phải thành viên nhóm).
 */
import { http, HttpResponse, type HttpHandler } from "msw";

import type {
  ActivityDto,
  ClassDto,
  ClassSummaryDto,
  CourseDto,
  EnrollmentDto,
  GroupDto,
  MemberDto,
  MyGroupDto,
  TeacherDto,
} from "@/lib/api/classroom/dto";
import type { PublicUserDto } from "@/lib/api/identity/dto";

export function buildClass(overrides: Partial<ClassDto> = {}): ClassDto {
  return {
    id: "class-1",
    course: "course-1",
    code: "SE100.N11",
    name: "Đồ án phần mềm",
    term: "HK1 2026–2027",
    starts_on: "2026-09-01",
    ends_on: "2027-01-15",
    status: "OPEN",
    grouping_phase: "FORMING",
    grouping_locked_at: null,
    group_min_size: 3,
    group_max_size: 5,
    join_code_expires_at: null,
    version: 1,
    event_sequence: 0,
    created_at: "2026-08-01T00:00:00Z",
    updated_at: "2026-08-01T00:00:00Z",
    ...overrides,
  };
}

export function buildCourse(overrides: Partial<CourseDto> = {}): CourseDto {
  return { id: "course-1", code: "SE100", name: "Đồ án phần mềm", created_by_id: null, archived_at: null, ...overrides };
}

export function buildGroup(overrides: Partial<GroupDto> = {}): GroupDto {
  return {
    id: "group-1",
    class_section: "class-1",
    name: "Nhóm 1",
    status: "ACTIVE",
    invite_expires_at: null,
    source_version: 1,
    created_at: "2026-09-02T00:00:00Z",
    updated_at: "2026-09-02T00:00:00Z",
    ...overrides,
  };
}

export function buildMyGroupDto(overrides: Partial<MyGroupDto> = {}): MyGroupDto {
  return {
    id: "group-1",
    name: "Nhóm 1",
    status: "ACTIVE",
    member_count: 1,
    leader_id: "user-1",
    my_role: "MEMBER",
    members: [buildMember()],
    source_version: 1,
    invite_expires_at: null,
    is_recruiting: false,
    recruitment_note: "",
    needed_skills: null,
    updated_at: "2026-09-02T00:00:00Z",
    class_section: "class-1",
    ...overrides,
  };
}

export function buildMember(overrides: Partial<MemberDto> = {}): MemberDto {
  return {
    id: "member-1",
    group_id: "group-1",
    user_id: "user-1",
    enrollment_id: "enr-1",
    role: "MEMBER",
    status: "ACTIVE",
    joined_at: "2026-09-02T00:00:00Z",
    left_at: null,
    profile: { display_name: "Nguyễn Văn An", email: "an@st.edu.vn", student_id: "6451071001" },
    ...overrides,
  };
}

export function buildEnrollment(overrides: Partial<EnrollmentDto> = {}): EnrollmentDto {
  return {
    id: "enr-1",
    class_section_id: "class-1",
    user_id: "user-1",
    status: "ACTIVE",
    source: "SELF",
    enrolled_at: "2026-09-01T00:00:00Z",
    left_at: null,
    profile: { display_name: "Nguyễn Văn An", email: "an@st.edu.vn", student_id: "6451071001" },
    ...overrides,
  };
}

export function buildTeacher(overrides: Partial<TeacherDto> = {}): TeacherDto {
  return {
    id: "teacher-1",
    user_id: "teacher-user-1",
    role: "PRIMARY",
    status: "ACTIVE",
    assigned_at: "2026-08-01T00:00:00Z",
    left_at: null,
    ...overrides,
  };
}

export function buildActivity(overrides: Partial<ActivityDto> = {}): ActivityDto {
  return {
    id: "act-1",
    class_section_id: "class-1",
    actor_user_id: "teacher-user-1",
    verb: "class.created",
    subject_type: "ClassSection",
    subject_id: "class-1",
    changes: {},
    created_at: "2026-09-02T08:30:00Z",
    ...overrides,
  };
}

export interface ClassroomFixture {
  classes: ClassDto[];
  courses: CourseDto[];
  /** Ghi lại lệnh sửa/lưu trữ/mở lại môn học. */
  courseWrites?: { action: "PATCH" | "ARCHIVE" | "UNARCHIVE"; courseId: string; key: string | null; body: Record<string, unknown> }[];
  /** Lệnh ghi môn học trả lỗi này. */
  courseWriteError?: { status: number; code: string; message: string };
  teachers?: Record<string, TeacherDto[]>;
  enrollments?: Record<string, EnrollmentDto[]>;
  groups?: Record<string, GroupDto[]>;
  /** Chỉ nhóm có trong bảng này trả được thành viên; nhóm khác trả 404 như thật. */
  members?: Record<string, MemberDto[]>;
  users?: PublicUserDto[];
  /** Lịch sử theo mã lớp hoặc mã nhóm. */
  activities?: Record<string, ActivityDto[]>;
  /**
   * Kết quả `GET /classes/:id/my-group/` per lớp.
   * `null` = ghi danh nhưng chưa có nhóm; `"not-enrolled"` = 403 ENROLLMENT_REQUIRED.
   * Lớp không có key → trả `null` mặc định.
   */
  myGroup?: Record<string, MyGroupDto | null | "not-enrolled">;
}

export function envelope<T>(data: T, extra: { status?: number; hasNext?: boolean; nextCursor?: string | null } = {}) {
  const total = Array.isArray(data) ? data.length : 0;
  return HttpResponse.json(
    {
      success: true,
      message: "OK",
      data,
      meta: Array.isArray(data)
        ? {
            pagination: {
              total_count: total,
              page_size: 100,
              next_cursor: extra.nextCursor ?? null,
              prev_cursor: null,
              has_next: extra.hasNext ?? false,
            },
          }
        : null,
      error: null,
    },
    { status: extra.status ?? 200 },
  );
}

export function envelopeError(status: number, code: string, message: string) {
  return HttpResponse.json(
    { success: false, message, data: null, meta: null, error: { code, details: [] } },
    { status },
  );
}

export function classroomHandlers(fixture: ClassroomFixture): HttpHandler[] {
  /** Tạo tóm tắt lớp từ dữ liệu fixture (nếu không có trường thì dùng mặc định 0). */
  function summaryFrom(cls: ClassDto): ClassSummaryDto {
    const course = fixture.courses.find((c) => c.id === cls.course);
    const courseSummary = course
      ? { id: course.id, code: course.code, name: course.name }
      : { id: cls.course, code: cls.code, name: cls.name };
    const enrollments = fixture.enrollments?.[cls.id] ?? [];
    const groups = fixture.groups?.[cls.id] ?? [];
    return {
      class_id: cls.id,
      code: cls.code,
      name: cls.name,
      term: cls.term,
      status: cls.status,
      grouping_phase: cls.grouping_phase,
      group_min_size: cls.group_min_size,
      group_max_size: cls.group_max_size,
      course_summary: courseSummary,
      enrolled_active_count: enrollments.filter((e) => e.status === "ACTIVE").length,
      active_group_count: groups.filter((g) => g.status === "ACTIVE").length,
      students_without_team_count: 0,
      groups_below_min_size_count: 0,
      groups_without_project_count: 0,
      group_ids: groups.map((g) => g.id),
    };
  }

  async function writeCourse(request: Request, courseId: string, action: "PATCH" | "ARCHIVE" | "UNARCHIVE") {
    const body = (await request.json()) as Record<string, unknown>;
    fixture.courseWrites?.push({ action, courseId, key: request.headers.get("Idempotency-Key"), body });
    if (fixture.courseWriteError) {
      const { status, code, message } = fixture.courseWriteError;
      return envelopeError(status, code, message);
    }
    const index = fixture.courses.findIndex((course) => course.id === courseId);
    if (index < 0) return envelopeError(404, "RESOURCE_NOT_FOUND", "Không tìm thấy môn học.");
    const current = fixture.courses[index];
    fixture.courses[index] =
      action === "PATCH"
        ? { ...current, ...(body as Partial<CourseDto>) }
        : { ...current, archived_at: action === "ARCHIVE" ? "2026-12-07T00:00:00Z" : null };
    return envelope(fixture.courses[index]);
  }

  return [
    http.get("/api/classroom/classes/", () => envelope(fixture.classes)),
    http.get("/api/classroom/courses/", ({ request }) => {
      const archived = new URL(request.url).searchParams.get("archived");
      if (archived === "false") return envelope(fixture.courses.filter((course) => !course.archived_at));
      if (archived === "true") return envelope(fixture.courses.filter((course) => course.archived_at));
      return envelope(fixture.courses);
    }),
    http.patch("/api/classroom/courses/:courseId/", async ({ request, params }) =>
      writeCourse(request, String(params.courseId), "PATCH")),
    http.post("/api/classroom/courses/:courseId/archive/", async ({ request, params }) =>
      writeCourse(request, String(params.courseId), "ARCHIVE")),
    http.post("/api/classroom/courses/:courseId/unarchive/", async ({ request, params }) =>
      writeCourse(request, String(params.courseId), "UNARCHIVE")),
    http.get("/api/classroom/teacher/classes/summary/", () =>
      envelope(fixture.classes.map(summaryFrom))),
    http.get("/api/classroom/classes/:classId/", ({ params }) => {
      const found = fixture.classes.find((cls) => cls.id === params.classId);
      return found ? envelope(found) : envelopeError(404, "RESOURCE_NOT_FOUND", "Không tìm thấy lớp học.");
    }),
    http.get("/api/classroom/classes/:classId/my-join-requests/", () => envelope([])),
    http.get("/api/classroom/classes/:classId/open-groups/", () => envelope([])),
    http.get("/api/classroom/classes/:classId/unassigned-students/", () => envelope([])),
    http.get("/api/classroom/groups/:groupId/join-requests/", () => envelope([])),
    http.get("/api/classroom/groups/:groupId/topic/", () => envelope(null)),
    http.get("/api/classroom/groups/:groupId/", ({ params }) => {
      const group = Object.values(fixture.groups ?? {}).flat().find((item) => item.id === params.groupId);
      return group
        ? envelope({ ...group, is_recruiting: false, recruitment_note: "", needed_skills: [] })
        : envelopeError(404, "RESOURCE_NOT_FOUND", "Không tìm thấy nhóm học tập.");
    }),
    http.get("/api/classroom/classes/:classId/my-group/", ({ params, request }) => {
      const classId = String(params.classId);
      const found = fixture.classes.find((cls) => cls.id === classId);
      if (!found) return envelopeError(404, "RESOURCE_NOT_FOUND", "Không tìm thấy lớp học.");
      const explicit = fixture.myGroup?.[classId];
      if (explicit === "not-enrolled") {
        return envelopeError(403, "ENROLLMENT_REQUIRED", "Bạn không có ghi danh đang hoạt động.");
      }
      if (explicit !== undefined) {
        return envelope(explicit);
      }
      // Không khai báo: suy ra từ nhóm và thành viên của fixture theo người gọi (token `mock-access:<id>:...`).
      const userId = request.headers.get("Authorization")?.split(":")[1];
      for (const group of fixture.groups?.[classId] ?? []) {
        const members = fixture.members?.[group.id] ?? [];
        const mine = members.find((member) => member.user_id === userId && member.status === "ACTIVE");
        if (mine) {
          return envelope(
            buildMyGroupDto({
              id: group.id,
              name: group.name,
              status: group.status,
              leader_id: members.find((member) => member.role === "LEADER")?.user_id ?? null,
              source_version: group.source_version,
              invite_expires_at: group.invite_expires_at,
              class_section: classId,
              my_role: mine.role,
              member_count: members.length,
              members,
            }),
          );
        }
      }
      return envelope(null);
    }),
    http.get("/api/classroom/classes/:classId/teachers/", ({ params }) =>
      envelope(fixture.teachers?.[String(params.classId)] ?? [])),
    http.get("/api/classroom/classes/:classId/enrollments/", ({ params, request }) => {
      const status = new URL(request.url).searchParams.get("status");
      const enrollments = fixture.enrollments?.[String(params.classId)] ?? [];
      return envelope(status ? enrollments.filter((item) => item.status === status) : enrollments);
    }),
    http.get("/api/classroom/classes/:classId/groups/", ({ params }) =>
      envelope(fixture.groups?.[String(params.classId)] ?? [])),
    http.get("/api/classroom/groups/:groupId/members/", ({ params }) => {
      const members = fixture.members?.[String(params.groupId)];
      return members ? envelope(members) : envelopeError(404, "RESOURCE_NOT_FOUND", "Không tìm thấy nhóm học tập.");
    }),
    http.get("/api/classroom/classes/:classId/activities/", ({ params }) =>
      envelope(fixture.activities?.[String(params.classId)] ?? [])),
    http.get("/api/classroom/groups/:groupId/activities/", ({ params }) =>
      envelope(fixture.activities?.[String(params.groupId)] ?? [])),
    http.post("/api/auth/users/batch", async ({ request }) => {
      const { user_ids: ids } = (await request.json()) as { user_ids: string[] };
      return envelope({ users: (fixture.users ?? []).filter((user) => ids.includes(user.id)) });
    }),
  ];
}
