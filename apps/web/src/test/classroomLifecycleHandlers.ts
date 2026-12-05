import { http, HttpResponse } from "msw";
import type { ClassDto, EnrollmentDto, GroupDto, MemberDto } from "@/lib/api/classroom/dto";

export interface ClassroomLifecycleState {
  classes: ClassDto[];
  enrollments: EnrollmentDto[];
  groups: GroupDto[];
  members: MemberDto[];
  joinRequests?: { group_id: string; status: string }[];
  canManage?: (request: Request, classId: string) => boolean;
}

const success = (data: unknown) => HttpResponse.json({ success: true, message: "Đã cập nhật.", data, meta: null, error: null });
const failure = (status: number, code: string, message: string) => HttpResponse.json({ success: false, message, data: null, meta: null, error: { code, details: [] } }, { status });
const validReason = (reason: unknown) => typeof reason === "string" && reason.trim().length >= 1 && reason.trim().length <= 500;

/** Shared mutable state lets read handlers reflect successful lifecycle commands. */
export function createClassroomLifecycleHandlers(state: ClassroomLifecycleState) {
  const receipts = new Map<string, { body: string; data: unknown }>();
  async function command(request: Request, run: (body: Record<string, unknown>) => Response) {
    if (!request.headers.get("Authorization")) return failure(401, "AUTHENTICATION_REQUIRED", "Vui lòng đăng nhập để tiếp tục.");
    const key = request.headers.get("Idempotency-Key");
    if (!key) return failure(400, "IDEMPOTENCY_KEY_REQUIRED", "Vui lòng gửi lại thao tác.");
    const body = await request.json() as Record<string, unknown>;
    const serialized = JSON.stringify(body);
    const receiptKey = `${request.method}:${request.url}:${key}`;
    const receipt = receipts.get(receiptKey);
    if (receipt) return receipt.body === serialized ? success(receipt.data) : failure(409, "IDEMPOTENCY_CONFLICT", "Thao tác đã thay đổi. Vui lòng thực hiện lại.");
    const response = run(body);
    if (response.ok) {
      const envelope = await response.clone().json() as { data: unknown };
      receipts.set(receiptKey, { body: serialized, data: envelope.data });
    }
    return response;
  }
  const cancelRequests = (groupIds: Set<string>) => state.joinRequests?.forEach((item) => {
    if (groupIds.has(item.group_id) && item.status === "PENDING") item.status = "CANCELLED";
  });
  return [
    ...(["lock-grouping", "unlock-grouping"] as const).map((action) => http.post(`*/api/classroom/classes/:classId/${action}/`, ({ request, params }) => command(request, (body) => {
      const cls = state.classes.find((item) => item.id === params.classId);
      if (!cls) return failure(404, "NOT_FOUND", "Không tìm thấy lớp học.");
      if (state.canManage && !state.canManage(request, cls.id)) return failure(403, "PERMISSION_DENIED", "Bạn không có quyền quản lý lớp này.");
      if (cls.status !== "OPEN") return failure(409, "CLASS_NOT_OPEN", "Lớp không còn mở.");
      if (body.version !== cls.version) return failure(409, "VERSION_CONFLICT", "Lớp học đã thay đổi. Hãy tải lại dữ liệu.");
      if (action === "unlock-grouping" && !validReason(body.reason)) return failure(400, "VALIDATION_ERROR", "Lý do phải có từ 1 đến 500 ký tự.");
      if ((action === "lock-grouping" && cls.grouping_phase === "LOCKED") || (action === "unlock-grouping" && cls.grouping_phase === "FORMING")) return success(cls);
      const groups = state.groups.filter((item) => item.class_section === cls.id && item.status === "ACTIVE");
      if (action === "lock-grouping" && body.force !== true) {
        const activeMembers = state.members.filter((member) => member.status === "ACTIVE" && groups.some((group) => group.id === member.group_id));
        const unassigned = state.enrollments.some((item) => item.class_section_id === cls.id && item.status === "ACTIVE" && !activeMembers.some((member) => member.enrollment_id === item.id));
        const undersized = groups.some((group) => activeMembers.filter((member) => member.group_id === group.id).length < cls.group_min_size);
        if (unassigned || undersized) return failure(409, "GROUPING_PRECONDITIONS_UNMET", "Còn sinh viên chưa có nhóm hoặc nhóm chưa đủ sĩ số tối thiểu.");
      }
      cls.grouping_phase = action === "lock-grouping" ? "LOCKED" : "FORMING";
      cls.grouping_locked_at = action === "lock-grouping" ? new Date().toISOString() : null;
      cls.version += 1;
      if (action === "lock-grouping") cancelRequests(new Set(groups.map((group) => group.id)));
      return success(cls);
    }))),
    http.post("*/api/classroom/classes/:classId/enrollments/:enrollmentId/reactivate/", ({ request, params }) => command(request, (body) => {
      const cls = state.classes.find((item) => item.id === params.classId);
      const enrollment = state.enrollments.find((item) => item.id === params.enrollmentId && item.class_section_id === params.classId);
      if (!cls || !enrollment) return failure(404, "NOT_FOUND", "Không tìm thấy ghi danh.");
      if (state.canManage && !state.canManage(request, cls.id)) return failure(403, "PERMISSION_DENIED", "Bạn không có quyền quản lý lớp này.");
      if (cls.status !== "OPEN") return failure(409, "CLASS_NOT_OPEN", "Lớp không còn mở.");
      if (!validReason(body.reason)) return failure(400, "VALIDATION_ERROR", "Lý do phải có từ 1 đến 500 ký tự.");
      if (enrollment.status === "ACTIVE") return failure(409, "ENROLLMENT_ALREADY_ACTIVE", "Sinh viên hiện đang ghi danh trong lớp.");
      enrollment.status = "ACTIVE";
      enrollment.left_at = null;
      return success(enrollment);
    })),
    http.patch("*/api/classroom/groups/:groupId/", async ({ request, params }) => {
      const body = await request.clone().json() as Record<string, unknown>;
      // Returning no response lets later handlers handle unrelated group edits.
      if (body.status !== "ARCHIVED") return;
      return command(request, (body) => {
      const group = state.groups.find((item) => item.id === params.groupId);
      if (!group) return failure(404, "NOT_FOUND", "Không tìm thấy nhóm.");
      const cls = state.classes.find((item) => item.id === group.class_section);
      if (cls && state.canManage && !state.canManage(request, cls.id)) return failure(403, "PERMISSION_DENIED", "Bạn không có quyền quản lý lớp này.");
      if (cls?.status !== "OPEN") return failure(409, "CLASS_NOT_OPEN", "Lớp không còn mở.");
      if (body.version !== group.source_version) return failure(409, "VERSION_CONFLICT", "Nhóm đã thay đổi. Hãy tải lại dữ liệu.");
      if (group.status === "ARCHIVED") return failure(409, "GROUP_ARCHIVED", "Nhóm đã được lưu trữ.");
      if (body.status !== "ARCHIVED" || !validReason(body.reason)) return failure(400, "VALIDATION_ERROR", "Lý do phải có từ 1 đến 500 ký tự.");
      group.status = "ARCHIVED";
      group.source_version += 1;
      group.updated_at = new Date().toISOString();
      group.invite_expires_at = null;
      state.members.forEach((member) => { if (member.group_id === group.id && member.status === "ACTIVE") { member.status = "REMOVED"; member.left_at = group.updated_at; } });
      cancelRequests(new Set([group.id]));
      return success(group);
      });
    }),
  ];
}
