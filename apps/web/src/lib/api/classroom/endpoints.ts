import type { ApiClient } from "@/lib/api/client";
import type {
  AccessCodeDto,
  ActivityDto,
  AdjustResultDto,
  ClassDto,
  ClassSummaryDto,
  ClassStatus,
  CourseDto,
  EnrollmentDto,
  EnrollmentStatus,
  GroupDto,
  GroupStatus,
  ImportResultDto,
  MemberDto,
  MemberStatus,
  MyGroupDto,
  ProjectLinkDto,
  StudentRowInput,
  TeacherDto,
  TeacherRole,
  TeacherStatus,
} from "@/lib/api/classroom/dto";
import { collectAllPages, MAX_PAGE_SIZE, type ListMeta } from "@/lib/api/pagination";

const ROOT = "/api/classroom";

/** Số mục lịch sử hiển thị; chỉ trang đầu, không phân trang tiếp. */
const ACTIVITY_PAGE_SIZE = 50;

interface PageQuery<S extends string> {
  cursor?: string | null;
  pageSize?: number;
  status?: S;
}

function listUrl<S extends string>(path: string, { cursor, pageSize = MAX_PAGE_SIZE, status }: PageQuery<S>) {
  const params = new URLSearchParams({ page_size: String(pageSize) });
  if (cursor) params.set("cursor", cursor);
  if (status) params.set("status", status);
  return `${ROOT}${path}?${params.toString()}`;
}

async function fetchPage<T, S extends string>(client: ApiClient, path: string, query: PageQuery<S>) {
  const { data, meta } = await client.requestEnvelope<T[], ListMeta>(listUrl(path, query));
  return { data, meta };
}

/** Lớp nhìn thấy được theo vai trò: sinh viên = lớp đã ghi danh ACTIVE; giảng viên thêm lớp được phân công; admin tất cả. */
export function listClasses(client: ApiClient, status?: ClassDto["status"]) {
  return collectAllPages((cursor) => fetchPage<ClassDto, ClassDto["status"]>(client, "/classes/", { cursor, status }));
}

export async function getClass(client: ApiClient, classId: string) {
  const { data } = await client.requestEnvelope<ClassDto>(`${ROOT}/classes/${encodeURIComponent(classId)}/`);
  return data;
}

/**
 * Nhóm của người dùng hiện tại trong lớp.
 * - `null` khi có ghi danh nhưng chưa có nhóm.
 * - Ném `ApiError` 403 (`ENROLLMENT_REQUIRED`) khi người gọi không có ghi danh ACTIVE.
 * - Ném `ApiError` 404 khi không tìm thấy lớp.
 */
export async function getMyGroup(client: ApiClient, classId: string): Promise<MyGroupDto | null> {
  const { data } = await client.requestEnvelope<MyGroupDto | null>(
    `${ROOT}/classes/${encodeURIComponent(classId)}/my-group/`,
  );
  return data;
}

/** Danh sách môn không phân trang. `archived` lọc theo trạng thái lưu trữ; bỏ trống thì backend trả cả hai loại. */
export async function listCourses(client: ApiClient, archived?: "true" | "false" | "all") {
  const query = archived ? `?archived=${archived}` : "";
  const { data } = await client.requestEnvelope<CourseDto[]>(`${ROOT}/courses/${query}`);
  return data;
}

export function listClassTeachers(client: ApiClient, classId: string, status?: TeacherStatus) {
  return collectAllPages((cursor) =>
    fetchPage<TeacherDto, TeacherStatus>(client, `/classes/${encodeURIComponent(classId)}/teachers/`, { cursor, status }));
}

/** Chỉ giảng viên của lớp hoặc admin đọc được; sinh viên nhận 403. */
export function listEnrollments(client: ApiClient, classId: string, status?: EnrollmentStatus) {
  return collectAllPages((cursor) =>
    fetchPage<EnrollmentDto, EnrollmentStatus>(client, `/classes/${encodeURIComponent(classId)}/enrollments/`, { cursor, status }));
}

export function listClassGroups(client: ApiClient, classId: string, status?: GroupStatus) {
  return collectAllPages((cursor) =>
    fetchPage<GroupDto, GroupStatus>(client, `/classes/${encodeURIComponent(classId)}/groups/`, { cursor, status }));
}

/** Chỉ thành viên ACTIVE của nhóm hoặc giảng viên của lớp đọc được; người khác nhận 404. */
export function listGroupMembers(client: ApiClient, groupId: string, status?: MemberStatus) {
  return collectAllPages((cursor) =>
    fetchPage<MemberDto, MemberStatus>(client, `/groups/${encodeURIComponent(groupId)}/members/`, { cursor, status }));
}

export function listGroupProjects(client: ApiClient, groupId: string) {
  return collectAllPages((cursor) =>
    fetchPage<ProjectLinkDto, never>(client, `/groups/${encodeURIComponent(groupId)}/projects/`, { cursor }));
}

/** `Idempotency-Key` bắt buộc; sinh một lần cho mỗi ý định của người dùng. */
export async function joinClass(client: ApiClient, code: string, idempotencyKey: string) {
  const { data } = await client.requestEnvelope<EnrollmentDto>(`${ROOT}/classes/join/`, {
    method: "POST",
    body: { code },
    idempotencyKey,
  });
  return data;
}

interface CommandOptions {
  idempotencyKey: string;
}

/** Tạo nhóm; người gọi thành Trưởng nhóm, hoặc `leaderId` khi giảng viên tạo hộ (sinh viên ACTIVE chưa có nhóm). */
export async function createGroup(
  client: ApiClient,
  input: { classId: string; name: string; leaderId?: string } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<GroupDto>(`${ROOT}/groups/`, {
    method: "POST",
    body: { class_id: input.classId, name: input.name, leader_id: input.leaderId },
    idempotencyKey: input.idempotencyKey,
  });
  return data;
}

export async function joinGroup(client: ApiClient, input: { code: string } & CommandOptions) {
  const { data } = await client.requestEnvelope<GroupDto>(`${ROOT}/groups/join/`, {
    method: "POST",
    body: { code: input.code },
    idempotencyKey: input.idempotencyKey,
  });
  return data;
}

export async function patchGroup(
  client: ApiClient,
  groupId: string,
  input: { version: number; name?: string; status?: GroupStatus } & CommandOptions,
) {
  const { idempotencyKey, ...body } = input;
  const { data } = await client.requestEnvelope<GroupDto>(`${ROOT}/groups/${encodeURIComponent(groupId)}/`, {
    method: "PATCH",
    body,
    idempotencyKey,
  });
  return data;
}

/** Cấp mã mới (`enabled: true`, hạn mặc định 7 ngày) hoặc tắt mã. Mã thô chỉ có trong kết quả cấp. */
export async function issueGroupInviteCode(
  client: ApiClient,
  groupId: string,
  input: { version: number; enabled: boolean; expiresAt?: string } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<AccessCodeDto>(
    `${ROOT}/groups/${encodeURIComponent(groupId)}/invite-code/`,
    {
      method: "POST",
      body: { version: input.version, enabled: input.enabled, expires_at: input.expiresAt },
      idempotencyKey: input.idempotencyKey,
    },
  );
  return data;
}

type MemberCommand = "leave" | "remove-member" | "transfer-leader";

async function memberCommand(
  client: ApiClient,
  groupId: string,
  command: MemberCommand,
  body: { version: number; reason: string; user_id?: string; dissolve_if_sole_member?: boolean },
  idempotencyKey: string,
) {
  const { data } = await client.requestEnvelope<GroupDto>(`${ROOT}/groups/${encodeURIComponent(groupId)}/${command}/`, {
    method: "POST",
    body,
    idempotencyKey,
  });
  return data;
}

/** `dissolveIfSoleMember` chỉ gửi khi người dùng đã xác nhận giải thể; thiếu trường này backend từ chối Trưởng nhóm duy nhất rời nhóm. */
export function leaveGroup(
  client: ApiClient,
  groupId: string,
  input: { version: number; reason: string; dissolveIfSoleMember?: boolean } & CommandOptions,
) {
  return memberCommand(
    client,
    groupId,
    "leave",
    {
      version: input.version,
      reason: input.reason,
      ...(input.dissolveIfSoleMember ? { dissolve_if_sole_member: true } : {}),
    },
    input.idempotencyKey,
  );
}

export function transferLeader(
  client: ApiClient,
  groupId: string,
  input: { version: number; reason: string; userId: string } & CommandOptions,
) {
  return memberCommand(
    client,
    groupId,
    "transfer-leader",
    { version: input.version, reason: input.reason, user_id: input.userId },
    input.idempotencyKey,
  );
}

export function removeMember(
  client: ApiClient,
  groupId: string,
  input: { version: number; reason: string; userId: string } & CommandOptions,
) {
  return memberCommand(
    client,
    groupId,
    "remove-member",
    { version: input.version, reason: input.reason, user_id: input.userId },
    input.idempotencyKey,
  );
}

/** Tổng số bản ghi qua `meta.pagination.total_count`, chỉ tải một phần tử. */
async function countOf(client: ApiClient, path: string, status: string): Promise<number> {
  const { meta } = await client.requestEnvelope<unknown[], ListMeta>(
    `${ROOT}${path}?page_size=1&status=${status}`,
  );
  return meta?.pagination.total_count ?? 0;
}

/** Chỉ giảng viên của lớp hoặc admin đếm được ghi danh. */
export function countActiveEnrollments(client: ApiClient, classId: string) {
  return countOf(client, `/classes/${encodeURIComponent(classId)}/enrollments/`, "ACTIVE");
}

export function countActiveGroups(client: ApiClient, classId: string) {
  return countOf(client, `/classes/${encodeURIComponent(classId)}/groups/`, "ACTIVE");
}

export async function createCourse(client: ApiClient, input: { code: string; name: string } & CommandOptions) {
  const { data } = await client.requestEnvelope<CourseDto>(`${ROOT}/courses/`, {
    method: "POST",
    body: { code: input.code, name: input.name },
    idempotencyKey: input.idempotencyKey,
  });
  return data;
}

/** Sửa mã hoặc tên môn do mình tạo; chỉ gửi trường có trong `fields`. */
export async function patchCourse(
  client: ApiClient,
  courseId: string,
  input: { fields: { code?: string; name?: string } } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<CourseDto>(`${ROOT}/courses/${encodeURIComponent(courseId)}/`, {
    method: "PATCH",
    body: input.fields,
    idempotencyKey: input.idempotencyKey,
  });
  return data;
}

/** Lưu trữ (ngừng dùng) hoặc mở lại một môn; hai lệnh không có nội dung ngoài `{}`. */
export async function setCourseArchived(
  client: ApiClient,
  courseId: string,
  input: { archived: boolean } & CommandOptions,
) {
  const action = input.archived ? "archive" : "unarchive";
  const { data } = await client.requestEnvelope<CourseDto>(
    `${ROOT}/courses/${encodeURIComponent(courseId)}/${action}/`,
    { method: "POST", body: {}, idempotencyKey: input.idempotencyKey },
  );
  return data;
}

export interface ClassFields {
  name: string;
  term: string;
  startsOn: string;
  endsOn: string;
  groupMinSize: number;
  groupMaxSize: number;
}

export async function createClass(
  client: ApiClient,
  input: ClassFields & { courseId: string; code: string } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<ClassDto>(`${ROOT}/classes/`, {
    method: "POST",
    body: {
      course_id: input.courseId,
      code: input.code,
      name: input.name,
      term: input.term,
      starts_on: input.startsOn,
      ends_on: input.endsOn,
      group_min_size: input.groupMinSize,
      group_max_size: input.groupMaxSize,
    },
    idempotencyKey: input.idempotencyKey,
  });
  return data;
}

/** Sửa lớp: chỉ gửi các trường có mặt; `version` là `Class.version` đang hiển thị. */
export async function patchClass(
  client: ApiClient,
  classId: string,
  input: Partial<ClassFields> & { version: number } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<ClassDto>(`${ROOT}/classes/${encodeURIComponent(classId)}/`, {
    method: "PATCH",
    body: {
      version: input.version,
      name: input.name,
      term: input.term,
      starts_on: input.startsOn,
      ends_on: input.endsOn,
      group_min_size: input.groupMinSize,
      group_max_size: input.groupMaxSize,
    },
    idempotencyKey: input.idempotencyKey,
  });
  return data;
}

export async function setClassState(
  client: ApiClient,
  classId: string,
  input: { version: number; status: ClassStatus } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<ClassDto>(`${ROOT}/classes/${encodeURIComponent(classId)}/state/`, {
    method: "POST",
    body: { version: input.version, status: input.status },
    idempotencyKey: input.idempotencyKey,
  });
  return data;
}

/** Cấp mã mới (hạn mặc định 7 ngày) hoặc tắt mã. Mã thô chỉ có trong kết quả cấp. */
export async function issueClassJoinCode(
  client: ApiClient,
  classId: string,
  input: { version: number; enabled: boolean } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<AccessCodeDto>(
    `${ROOT}/classes/${encodeURIComponent(classId)}/join-code/`,
    {
      method: "POST",
      body: { version: input.version, enabled: input.enabled },
      idempotencyKey: input.idempotencyKey,
    },
  );
  return data;
}

/** Chốt giai đoạn lập nhóm; `force` chỉ gửi sau khi giảng viên xác nhận bỏ qua điều kiện. */
export async function lockGrouping(client: ApiClient, classId: string, input: { version: number; force?: boolean } & CommandOptions) {
  const { data } = await client.requestEnvelope<ClassDto>(
    `${ROOT}/classes/${encodeURIComponent(classId)}/lock-grouping/`,
    { method: "POST", body: { version: input.version, ...(input.force === undefined ? {} : { force: input.force }) }, idempotencyKey: input.idempotencyKey },
  );
  return data;
}

/** Phân công hoặc cho nghỉ giảng viên (`status: "LEFT"`). Trả về lớp với `version` mới. */
export async function assignTeacher(
  client: ApiClient,
  classId: string,
  input: { version: number; userId: string; role: TeacherRole; status: TeacherStatus } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<ClassDto>(
    `${ROOT}/classes/${encodeURIComponent(classId)}/teachers/assign/`,
    {
      method: "POST",
      body: { version: input.version, user_id: input.userId, role: input.role, status: input.status },
      idempotencyKey: input.idempotencyKey,
    },
  );
  return data;
}

/** Tối đa 100 dòng mỗi request; người gọi chia lô. Một Idempotency-Key cho một lô. */
export const MAX_STUDENTS_PER_REQUEST = 100;

export async function addStudents(
  client: ApiClient,
  classId: string,
  students: readonly StudentRowInput[],
  idempotencyKey: string,
) {
  const { data } = await client.requestEnvelope<ImportResultDto>(
    `${ROOT}/classes/${encodeURIComponent(classId)}/students/`,
    { method: "POST", body: { students }, idempotencyKey },
  );
  return data;
}

/** Giảng viên loại sinh viên khỏi lớp; kết thúc luôn thành viên nhóm của họ (trừ trưởng nhóm, xem `adjustMember`). */
export async function exitEnrollment(
  client: ApiClient,
  classId: string,
  enrollmentId: string,
  input: { reason: string } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<EnrollmentDto>(
    `${ROOT}/classes/${encodeURIComponent(classId)}/enrollments/${encodeURIComponent(enrollmentId)}/exit/`,
    { method: "POST", body: { reason: input.reason }, idempotencyKey: input.idempotencyKey },
  );
  return data;
}

/** Chuyển sinh viên sang nhóm khác, xếp vào nhóm hoặc bỏ khỏi nhóm (`targetGroupId: null`). Trưởng nhóm phải có người kế nhiệm. */
export async function adjustMember(
  client: ApiClient,
  classId: string,
  input: { userId: string; targetGroupId: string | null; successorUserId?: string; reason: string } & CommandOptions,
) {
  const { data } = await client.requestEnvelope<AdjustResultDto>(
    `${ROOT}/classes/${encodeURIComponent(classId)}/adjust-member/`,
    {
      method: "POST",
      body: {
        user_id: input.userId,
        target_group_id: input.targetGroupId,
        successor_user_id: input.successorUserId,
        reason: input.reason,
      },
      idempotencyKey: input.idempotencyKey,
    },
  );
  return data;
}

/** Trang đầu của lịch sử (mới nhất trước, theo thứ tự backend trả); giảng viên của lớp hoặc admin. */
export async function listClassActivities(client: ApiClient, classId: string) {
  const { data } = await fetchPage<ActivityDto, never>(client, `/classes/${encodeURIComponent(classId)}/activities/`, {
    pageSize: ACTIVITY_PAGE_SIZE,
  });
  return data;
}

/** Thành viên nhóm hoặc giảng viên của lớp đọc được. */
export async function listGroupActivities(client: ApiClient, groupId: string) {
  const { data } = await fetchPage<ActivityDto, never>(client, `/groups/${encodeURIComponent(groupId)}/activities/`, {
    pageSize: ACTIVITY_PAGE_SIZE,
  });
  return data;
}

/** Danh sách lớp giảng viên phụ trách kèm số liệu tổng hợp. Chỉ có ở `GET /teacher/classes/summary/`. */
export async function listTeacherClassSummaries(client: ApiClient): Promise<ClassSummaryDto[]> {
  return collectAllPages((cursor) =>
    fetchPage<ClassSummaryDto, never>(client, "/teacher/classes/summary/", { cursor }),
  );
}
