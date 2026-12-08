import { http, HttpResponse } from "msw";
import { envelope, envelopeError } from "@/test/classroomHandlers";
import { buildJoinRequest, buildTopic, type GroupFormationFixture } from "@/test/groupFormationFixtures";
import type { RecruitmentInput, MemberProfileInput, TopicDraftInput, TopicReviewInput } from "@/lib/api/classroom/groupFormationEndpoints";

const ROOT = "/api/classroom";
const fail = (code: string, status = 409) => envelopeError(status, code, "Không thể thực hiện thao tác.");
const page = <T,>(items: T[], request: Request) => {
  const url = new URL(request.url);
  const offset = Number(url.searchParams.get("cursor") ?? 0);
  const size = Math.max(1, Number(url.searchParams.get("page_size") ?? 100));
  const next = offset + size < items.length ? String(offset + size) : null;
  return HttpResponse.json({ success: true, message: "Đã tải danh sách.", data: items.slice(offset, offset + size), meta: { pagination: { total_count: items.length, page_size: size, next_cursor: next, prev_cursor: null, has_next: next !== null } }, error: null });
};
/** Test-only state: caller chooses the authenticated role; production authorization remains server-owned. */
export function createGroupFormationHandlers(fixture: GroupFormationFixture) {
  const open = () => fixture.classOpen ? null : fail("CLASS_NOT_OPEN");
  const leader = () => fixture.actor === "leader" ? null : fail("PERMISSION_DENIED", 403);
  return [
    http.get(`${ROOT}/classes/:classId/open-groups/`, ({ request }) => {
      const url = new URL(request.url); const search = (url.searchParams.get("search") ?? "").toLowerCase(); const skill = (url.searchParams.get("skill") ?? "").toLowerCase();
      return page(fixture.openGroups.filter((group) => `${group.name} ${group.recruitment_note}`.toLowerCase().includes(search) && (!skill || group.needed_skills.some((value) => value.toLowerCase() === skill))).map((group) => ({ ...group, my_request_status: fixture.requests.find((item) => item.group_id === group.id && item.user_id === fixture.userId && item.status === "PENDING")?.status ?? null })), request);
    }),
    http.get(`${ROOT}/classes/:classId/unassigned-students/`, ({ request }) => page(fixture.students, request)),
    http.get(`${ROOT}/classes/:classId/my-join-requests/`, ({ request }) => page(fixture.requests.filter((item) => item.user_id === fixture.userId && (!new URL(request.url).searchParams.get("status") || item.status === new URL(request.url).searchParams.get("status"))), request)),
    http.get(`${ROOT}/groups/:groupId/`, ({ params }) => {
      const group = fixture.groups.find((item) => item.id === params.groupId); return group ? envelope(group) : fail("RESOURCE_NOT_FOUND", 404);
    }),
    http.get(`${ROOT}/groups/:groupId/join-requests/`, ({ params, request }) => leader() ?? page(fixture.requests.filter((item) => item.group_id === params.groupId && item.status === "PENDING"), request)),
    http.post(`${ROOT}/groups/:groupId/join-requests/`, async ({ params, request }) => {
      if (open()) return open()!;
      if (!request.headers.has("Idempotency-Key")) return fail("VALIDATION_ERROR", 400);
      if (fixture.requests.some((item) => item.user_id === fixture.userId && item.status === "PENDING")) return fail("PENDING_JOIN_REQUEST_EXISTS");
      const group = fixture.openGroups.find((item) => item.id === params.groupId);
      if (!group) return fail("GROUP_NOT_RECRUITING");
      if (group.member_count >= group.max_size) return fail("GROUP_FULL");
      const body = await request.json() as { message?: string };
      const created = buildJoinRequest({ id: crypto.randomUUID(), group_id: group.id, group_name: group.name, user_id: fixture.userId, message: body.message ?? "" }); fixture.requests.push(created); return envelope(created);
    }),
    http.post(`${ROOT}/groups/:groupId/join-requests/:requestId/:action/`, async ({ params, request }) => {
      if (open()) return open()!;
      if (!request.headers.has("Idempotency-Key")) return fail("VALIDATION_ERROR", 400);
      const item = fixture.requests.find((value) => value.id === params.requestId && value.group_id === params.groupId);
      if (!item) return fail("RESOURCE_NOT_FOUND", 404);
      if (item.status !== "PENDING") return fail("JOIN_REQUEST_NOT_PENDING");
      if (params.action === "cancel") { if (item.user_id !== fixture.userId) return fail("PERMISSION_DENIED", 403); item.status = "CANCELLED"; }
      else {
        if (leader()) return leader()!;
        const group = fixture.openGroups.find((value) => value.id === params.groupId);
        if (params.action === "approve" && group && group.member_count >= group.max_size) return fail("GROUP_FULL");
        const body = await request.json() as { review_note?: string }; item.review_note = body.review_note ?? "";
        item.status = params.action === "approve" ? "APPROVED" : "REJECTED";
        if (item.status === "APPROVED" && group) { group.member_count++; fixture.students = fixture.students.filter((student) => student.user_id !== item.user_id); }
      }
      return envelope(item);
    }),
    http.patch(`${ROOT}/groups/:groupId/`, async ({ params, request }) => {
      if (!request.headers.has("Idempotency-Key")) return fail("IDEMPOTENCY_KEY_REQUIRED", 400);
      if (open() || leader()) return open() ?? leader()!;
      const group = fixture.groups.find((item) => item.id === params.groupId); if (!group) return fail("RESOURCE_NOT_FOUND", 404);
      const body = await request.json() as RecruitmentInput;
      if (body.version !== group.source_version) return fail("VERSION_CONFLICT");
      Object.assign(group, body, { source_version: group.source_version + 1 });
      const visible = fixture.openGroups.find((item) => item.id === group.id);
      if (visible) Object.assign(visible, { recruitment_note: body.recruitment_note, needed_skills: body.needed_skills });
      if (!body.is_recruiting) fixture.openGroups = fixture.openGroups.filter((item) => item.id !== group.id);
      return envelope(group);
    }),
    http.patch(`${ROOT}/groups/:groupId/members/me/`, async ({ request }) => {
      if (open()) return open()!;
      const body = await request.json() as MemberProfileInput;
      Object.assign(fixture.member, body); return envelope(fixture.member);
    }),
    http.get(`${ROOT}/groups/:groupId/topic/`, ({ params }) => envelope(fixture.topics[String(params.groupId)] ?? null)),
    http.put(`${ROOT}/groups/:groupId/topic/`, async ({ params, request }) => {
      if (open() || leader()) return open() ?? leader()!;
      const id = String(params.groupId); const old = fixture.topics[id]; const body = await request.json() as TopicDraftInput;
      if (old && old.version !== body.version) return fail("VERSION_CONFLICT");
      if (old && !["DRAFT", "REVISION_REQUESTED", "REJECTED"].includes(old.status)) return fail("TOPIC_NOT_EDITABLE");
      const topic = buildTopic({ ...old, ...body, group_id: id, version: old ? old.version + 1 : 1, status: "DRAFT" }); fixture.topics[id] = topic; return envelope(topic);
    }),
    http.post(`${ROOT}/groups/:groupId/topic/:action/`, async ({ params, request }) => {
      if (open()) return open()!;
      if (!request.headers.has("Idempotency-Key")) return fail("VALIDATION_ERROR", 400);
      const topic = fixture.topics[String(params.groupId)]; if (!topic) return fail("RESOURCE_NOT_FOUND", 404);
      const body = await request.json() as TopicReviewInput;
      if (topic.version !== body.version) return fail("VERSION_CONFLICT");
      if (params.action === "submit") {
        if (leader()) return leader()!;
        if (topic.status !== "DRAFT") return fail("TOPIC_NOT_SUBMITTABLE"); topic.status = "PENDING";
      } else {
        if (fixture.actor !== "teacher") return fail("PERMISSION_DENIED", 403);
        if (topic.status !== "PENDING") return fail("TOPIC_NOT_PENDING");
        if (body.decision !== "APPROVED" && !body.feedback.trim()) return fail("VALIDATION_ERROR", 400);
        topic.status = body.decision; topic.teacher_feedback = body.feedback;
      }
      topic.version++; return envelope(topic);
    }),
  ];
}
