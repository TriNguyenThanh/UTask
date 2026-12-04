import { toCourseDetail, toCourseEnrollment, membershipOf, instructorNameOf, type MyGroup } from "@/lib/api/classroom/adapters";
import type { CourseEnrollment } from "@/features/my-work/types";
import {
  getClass,
  getMyGroup,
  listClassTeachers,
  listCourses,
  listClasses,
} from "@/lib/api/classroom/endpoints";
import type { ClassDto, GroupStatus } from "@/lib/api/classroom/dto";
import type { ApiClient } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { usersBatch } from "@/lib/api/identity/endpoints";

/**
 * Lấy nhóm của người dùng hiện tại trong lớp qua endpoint `/my-group/`.
 * - `null`: có ghi danh ACTIVE nhưng chưa có nhóm.
 * - `"not-enrolled"`: người gọi không có ghi danh ACTIVE trong lớp (403 ENROLLMENT_REQUIRED).
 * - Ném lỗi khi lớp không tồn tại (404) hoặc lỗi server.
 */
export async function loadMyGroup(client: ApiClient, classId: string): Promise<MyGroup | null | "not-enrolled"> {
  try {
    const dto = await getMyGroup(client, classId);
    if (!dto) return null;
    // Dựng GroupDto từ các trường có trong MyGroupDto để tương thích với adapters hiện có.
    const group = {
      id: dto.id,
      class_section: dto.class_section,
      name: dto.name,
      status: dto.status as GroupStatus,
      invite_expires_at: dto.invite_expires_at,
      source_version: dto.source_version,
      created_at: dto.created_at ?? dto.updated_at,
      updated_at: dto.updated_at,
    };
    return { group, members: dto.members, myRole: dto.my_role };
  } catch (error) {
    if (error instanceof ApiError && error.status === 403 && error.code === "ENROLLMENT_REQUIRED") {
      return "not-enrolled";
    }
    throw error;
  }
}

/**
 * Danh sách lớp đang học của sinh viên — lọc bỏ lớp giảng viên (trả `"not-enrolled"`).
 * Tốn 1 request mỗi lớp cho tới khi BE có bộ lọc (BE-01).
 */
export async function loadCourseEnrollments(client: ApiClient, userId: string) {
  const [classes, courses] = await Promise.all([listClasses(client), listCourses(client)]);
  const courseById = new Map(courses.map((c) => [c.id, c]));
  const results = await Promise.all(
    classes.map(async (cls: ClassDto) => {
      const mine = await loadMyGroup(client, cls.id);
      if (mine === "not-enrolled") return null;
      return toCourseEnrollment(cls, courseById.get(cls.course), membershipOf(userId, mine));
    }),
  );
  return results.filter((e): e is CourseEnrollment => e !== null);
}

async function loadInstructorName(client: ApiClient, classId: string): Promise<string> {
  try {
    const teachers = await listClassTeachers(client, classId, "ACTIVE");
    const users = await usersBatch(client, teachers.map((teacher) => teacher.user_id));
    return instructorNameOf(teachers, users);
  } catch {
    // Tên giảng viên chỉ để hiển thị; lỗi tra cứu không được làm hỏng cả trang.
    return "";
  }
}

export async function loadCourseDetail(client: ApiClient, userId: string, classId: string) {
  const cls: ClassDto = await getClass(client, classId);
  const [courses, instructorName, mine] = await Promise.all([
    listCourses(client),
    loadInstructorName(client, classId),
    loadMyGroup(client, classId),
  ]);
  if (mine === "not-enrolled") {
    throw new ApiError({ status: 404, message: "Không tìm thấy lớp học.", code: "RESOURCE_NOT_FOUND" });
  }
  const courseById = new Map(courses.map((c) => [c.id, c]));
  return toCourseDetail({ userId, cls, course: courseById.get(cls.course), instructorName, mine });
}
