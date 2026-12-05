import { describe, expect, it } from "vitest";
import { http } from "msw";
import { createApiClient } from "@/lib/api/client";
import { lockGrouping } from "@/lib/api/classroom/endpoints";
import { archiveGroup, reactivateEnrollment, unlockGrouping } from "@/lib/api/classroom/lifecycleEndpoints";
import { server } from "@/mocks/server";
import { buildClass, buildEnrollment, buildGroup, buildMember, envelope } from "@/test/classroomHandlers";
import { createClassroomLifecycleHandlers, type ClassroomLifecycleState } from "@/test/classroomLifecycleHandlers";

const client = createApiClient({ baseUrl: "http://localhost", getAccessToken: () => "token", onUnauthorized: () => undefined });
const KEY = "11111111-1111-4111-8111-111111111111";
function state(): ClassroomLifecycleState {
  return { classes: [buildClass()], enrollments: [buildEnrollment()], groups: [buildGroup()], members: [buildMember()], joinRequests: [{ group_id: "group-1", status: "PENDING" }] };
}

describe("lệnh vòng đời lớp và nhóm", () => {
  it("gửi đúng phương thức, phiên bản, lý do và khóa chống lặp cho từng lệnh", async () => {
    const seen: { method: string; body: unknown; key: string | null }[] = [];
    const capture = async ({ request }: { request: Request }) => {
      seen.push({ method: request.method, body: await request.json(), key: request.headers.get("Idempotency-Key") });
      return envelope({});
    };
    server.use(http.post("*/api/classroom/classes/:id/unlock-grouping/", capture), http.post("*/api/classroom/classes/:id/enrollments/:eid/reactivate/", capture), http.patch("*/api/classroom/groups/:id/", capture));
    await unlockGrouping(client, "class-1", { version: 4, reason: "Mở lại", idempotencyKey: KEY });
    await reactivateEnrollment(client, "class-1", "enr-1", { reason: "Học lại", idempotencyKey: KEY });
    await archiveGroup(client, "group-1", { version: 7, reason: "Giải thể", idempotencyKey: KEY });
    expect(seen).toEqual([
      { method: "POST", body: { version: 4, reason: "Mở lại" }, key: KEY },
      { method: "POST", body: { reason: "Học lại" }, key: KEY },
      { method: "PATCH", body: { version: 7, status: "ARCHIVED", reason: "Giải thể" }, key: KEY },
    ]);
  });

  it("chỉ chốt khi đủ điều kiện hoặc gửi force, rồi mở lại bằng phiên bản mới", async () => {
    const data = state();
    server.use(...createClassroomLifecycleHandlers(data));
    await expect(lockGrouping(client, "class-1", { version: 1, idempotencyKey: KEY })).rejects.toMatchObject({ status: 409, code: "GROUPING_PRECONDITIONS_UNMET" });
    expect(data.classes[0].version).toBe(1);
    const locked = await lockGrouping(client, "class-1", { version: 1, force: true, idempotencyKey: "22222222-2222-4222-8222-222222222222" });
    expect(locked).toMatchObject({ version: 2, grouping_phase: "LOCKED" });
    expect(data.joinRequests?.[0].status).toBe("CANCELLED");
    const opened = await unlockGrouping(client, "class-1", { version: 2, reason: "x", idempotencyKey: KEY });
    expect(opened).toMatchObject({ version: 3, grouping_phase: "FORMING", grouping_locked_at: null });
  });

  it("khôi phục sinh viên nhưng không phục hồi thành viên nhóm cũ", async () => {
    const data = state();
    data.enrollments[0].status = "REMOVED";
    data.members[0].status = "REMOVED";
    server.use(...createClassroomLifecycleHandlers(data));
    expect(await reactivateEnrollment(client, "class-1", "enr-1", { reason: "Học tiếp", idempotencyKey: KEY })).toMatchObject({ status: "ACTIVE", left_at: null });
    expect(data.members[0].status).toBe("REMOVED");
  });

  it("lưu trữ giải phóng thành viên, hủy yêu cầu chờ và phát lại kết quả không tăng phiên bản hai lần", async () => {
    const data = state();
    server.use(...createClassroomLifecycleHandlers(data));
    const input = { version: 1, reason: "Giải thể", idempotencyKey: KEY };
    const archived = await archiveGroup(client, "group-1", input);
    expect(archived).toMatchObject({ status: "ARCHIVED", source_version: 2 });
    expect(data.members[0].status).toBe("REMOVED");
    expect(data.joinRequests?.[0].status).toBe("CANCELLED");
    expect(await archiveGroup(client, "group-1", input)).toEqual(archived);
    expect(data.groups[0].source_version).toBe(2);
  });

  it.each(["", " ", "x".repeat(501)])("từ chối lý do không hợp lệ cho mở lại, khôi phục và lưu trữ (%s)", async (reason) => {
    const data = state();
    data.enrollments[0].status = "LEFT";
    server.use(...createClassroomLifecycleHandlers(data));
    await expect(unlockGrouping(client, "class-1", { version: 1, reason, idempotencyKey: KEY })).rejects.toMatchObject({ status: 400 });
    await expect(reactivateEnrollment(client, "class-1", "enr-1", { reason, idempotencyKey: KEY })).rejects.toMatchObject({ status: 400 });
    await expect(archiveGroup(client, "group-1", { version: 1, reason, idempotencyKey: KEY })).rejects.toMatchObject({ status: 400 });
  });

  it("giữ mã xung đột phiên bản, lớp đóng và từ chối quyền", async () => {
    const data = state();
    server.use(...createClassroomLifecycleHandlers(data));
    await expect(unlockGrouping(client, "class-1", { version: 99, reason: "a", idempotencyKey: KEY })).rejects.toMatchObject({ status: 409, code: "VERSION_CONFLICT" });
    data.classes[0].status = "CLOSED";
    await expect(archiveGroup(client, "group-1", { version: 1, reason: "a", idempotencyKey: KEY })).rejects.toMatchObject({ status: 409, code: "CLASS_NOT_OPEN" });
    data.classes[0].status = "OPEN";
    data.canManage = () => false;
    await expect(reactivateEnrollment(client, "class-1", "enr-1", { reason: "a", idempotencyKey: KEY })).rejects.toMatchObject({ status: 403 });
  });

  it("để các thay đổi nhóm không phải lưu trữ được xử lý bởi handler phía sau", async () => {
    server.use(...createClassroomLifecycleHandlers(state()), http.patch("*/api/classroom/groups/:id/", () => envelope({ name: "Tên mới" })));
    expect(await client.requestEnvelope("/api/classroom/groups/group-1/", { method: "PATCH", body: { name: "Tên mới" }, idempotencyKey: KEY })).toMatchObject({ data: { name: "Tên mới" } });
  });
});
