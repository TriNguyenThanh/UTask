import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it, vi } from "vitest";
import { GroupFormationDirectory, PendingJoinRequests } from "@/features/courses/components/GroupFormationDirectory";
import { GroupJoinRequestInbox, GroupRecruitmentSettings, MemberProfileSettings } from "@/features/courses/components/GroupMembershipSettings";
import { actOnJoinRequest, updateMemberProfile, updateRecruitment } from "@/lib/api/classroom/groupFormationEndpoints";
import { createApiClient } from "@/lib/api/client";
import { groupFormationErrorMessage } from "@/features/courses/lib/groupFormationErrors";
import { ApiError } from "@/lib/api/errors";
import { server } from "@/mocks/server";
import { envelope } from "@/test/classroomHandlers";
import { buildGroupFormationFixture, buildJoinRequest } from "@/test/groupFormationFixtures";
import { createGroupFormationHandlers } from "@/test/groupFormationHandlers";
import { renderApp } from "@/test/render";
const client = createApiClient({ baseUrl: "http://localhost", getAccessToken: () => "token", onUnauthorized: () => undefined });
const member = { userId: "student-1", displayName: "An", studentId: "SV001", email: "", skill: "React", responsibility: "Lập trình", role: "member" as const };
const team = { teamId: "group-1", teamName: "Alpha", isLeader: true, memberCount: 2, maxMembers: 5, members: [], topic: null, repository: null, projectKey: null, projectId: null };

describe("group membership workflows", () => {
  it("sends a join request with its message and lets its author cancel", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); const fixture = buildGroupFormationFixture(); server.use(...createGroupFormationHandlers(fixture));
    const user = userEvent.setup(); renderApp(<><GroupFormationDirectory classId="class-1" canJoin /><PendingJoinRequests classId="class-1" /></>);
    await user.click(await screen.findByRole("button", { name: "Xin gia nhập" }));
    await user.type(screen.getByLabelText("Lời nhắn đến Trưởng nhóm"), "Em biết React"); await user.click(screen.getByRole("button", { name: "Gửi yêu cầu" }));
    await waitFor(() => expect(fixture.requests[0]?.message).toBe("Em biết React"));
    await user.click(await screen.findByRole("button", { name: "Hủy yêu cầu" }));
    await waitFor(() => expect(fixture.requests[0].status).toBe("CANCELLED"));
    expect(await screen.findByRole("button", { name: "Xin gia nhập" })).toBeEnabled();
  });
  it("lets a leader approve with a review note", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); const fixture = buildGroupFormationFixture({ actor: "leader", requests: [buildJoinRequest()] }); server.use(...createGroupFormationHandlers(fixture));
    const user = userEvent.setup(); renderApp(<GroupJoinRequestInbox team={team} canApprove />);
    await user.type(await screen.findByLabelText("Ghi chú phản hồi"), "Chào bạn"); await user.click(screen.getByRole("button", { name: "Duyệt gia nhập" }));
    await waitFor(() => expect(fixture.requests[0]).toMatchObject({ status: "APPROVED", review_note: "Chào bạn" }));
  });
  it("disables approval once grouping is locked but still allows rejection", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); server.use(...createGroupFormationHandlers(buildGroupFormationFixture({ actor: "leader", requests: [buildJoinRequest()] })));
    renderApp(<GroupJoinRequestInbox team={team} canApprove={false} />);
    expect(await screen.findByRole("button", { name: "Duyệt gia nhập" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Từ chối gia nhập" })).toBeEnabled();
    expect(screen.getByText(/Lớp đã chốt lập nhóm/)).toBeInTheDocument();
  });
  it("tells a student whose pending request was handled elsewhere what to do next", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); server.use(...createGroupFormationHandlers(buildGroupFormationFixture()));
    renderApp(<PendingJoinRequests classId="class-1" />);
    expect(await screen.findByText(/đã được xử lý/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tải lại" })).toBeInTheDocument();
  });
  it("disables approval for full groups but still allows rejection", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); server.use(...createGroupFormationHandlers(buildGroupFormationFixture({ actor: "leader", requests: [buildJoinRequest()] })));
    renderApp(<GroupJoinRequestInbox team={{ ...team, memberCount: 5 }} canApprove />);
    expect(await screen.findByRole("button", { name: "Duyệt gia nhập" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Từ chối gia nhập" })).toBeEnabled();
  });
  it("sends an idempotency key for recruitment settings but none for the member profile", async () => {
    const seen: { path: string; key: string | null; body: unknown }[] = [];
    server.use(http.patch("/api/classroom/groups/group-1/", async ({ request }) => { seen.push({ path: "group", key: request.headers.get("Idempotency-Key"), body: await request.json() }); return envelope({}); }), http.patch("/api/classroom/groups/group-1/members/me/", async ({ request }) => { seen.push({ path: "member", key: request.headers.get("Idempotency-Key"), body: await request.json() }); return envelope({}); }));
    await updateRecruitment(client, "group-1", { version: 2, is_recruiting: true, recruitment_note: "Tuyển", needed_skills: ["React"], idempotencyKey: "11111111-1111-4111-8111-111111111111" });
    await updateMemberProfile(client, "group-1", { skills: ["React"], responsibility: "Giao diện" });
    expect(seen.map((item) => item.key)).toEqual(["11111111-1111-4111-8111-111111111111", null]);
    expect(seen[0].body).toEqual({ version: 2, is_recruiting: true, recruitment_note: "Tuyển", needed_skills: ["React"] }); expect(seen[1].body).toEqual({ skills: ["React"], responsibility: "Giao diện" });
  });
  it("saves member skills and responsibility from the form", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); const fixture = buildGroupFormationFixture(); server.use(...createGroupFormationHandlers(fixture)); const user = userEvent.setup();
    renderApp(<MemberProfileSettings groupId="group-1" member={member} />);
    await user.clear(screen.getByLabelText("Kỹ năng (ngăn cách bằng dấu phẩy)")); await user.type(screen.getByLabelText("Kỹ năng (ngăn cách bằng dấu phẩy)"), "React, TypeScript");
    await user.click(screen.getByRole("button", { name: "Lưu hồ sơ nhóm" })); await waitFor(() => expect(fixture.member.skills).toEqual(["React", "TypeScript"]));
  });
  it("loads and saves recruitment fields with the displayed group version", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); const fixture = buildGroupFormationFixture({ actor: "leader" }); server.use(...createGroupFormationHandlers(fixture)); const initialVersion = fixture.groups[0].source_version; const user = userEvent.setup();
    renderApp(<GroupRecruitmentSettings groupId="group-1" />); await user.click(await screen.findByLabelText("Mở tuyển thành viên")); await user.click(screen.getByRole("button", { name: "Lưu tuyển thành viên" }));
    await waitFor(() => expect(fixture.groups[0]).toMatchObject({ is_recruiting: false, source_version: initialVersion + 1 }));
  });
  it("refuses a full-group approval even when called directly", async () => {
    const fixture = buildGroupFormationFixture({ actor: "leader", requests: [buildJoinRequest()] }); fixture.openGroups[0].member_count = 5; server.use(...createGroupFormationHandlers(fixture));
    await expect(actOnJoinRequest(client, { groupId: "group-1", requestId: "request-1", action: "approve", idempotencyKey: "key" })).rejects.toMatchObject({ status: 409, code: "GROUP_FULL" });
  });
  it.each(["VERSION_CONFLICT", "CLASS_NOT_OPEN", "SOLE_LEADER_DISSOLVE_REQUIRED", "GROUP_FULL", "GROUP_NOT_RECRUITING", "PENDING_JOIN_REQUEST_EXISTS", "JOIN_REQUEST_NOT_PENDING"])("maps %s without showing a raw server message", (code) => {
    const error = new ApiError({ status: 409, code, message: "raw internal exception" }); expect(groupFormationErrorMessage(error)).not.toContain("raw internal");
  });
});

it("reuses a join request key on retry and changes it when the message changes", async () => {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom");
  const keys: (string | null)[] = [];
  server.use(http.post("/api/classroom/groups/group-1/join-requests/", ({ request }) => {
    keys.push(request.headers.get("Idempotency-Key"));
    return Response.json({ success: false, message: "Không thể gửi.", data: null, meta: null, error: { code: "UNAVAILABLE", details: [] } }, { status: 503 });
  }), ...createGroupFormationHandlers(buildGroupFormationFixture()));
  const user = userEvent.setup();
  renderApp(<GroupFormationDirectory classId="class-1" canJoin />);
  await user.click(await screen.findByRole("button", { name: "Xin gia nhập" }));
  await user.type(screen.getByLabelText("Lời nhắn đến Trưởng nhóm"), "React");
  await user.click(screen.getByRole("button", { name: "Gửi yêu cầu" }));
  await waitFor(() => expect(keys).toHaveLength(1));
  await waitFor(() => expect(screen.getByRole("button", { name: "Gửi yêu cầu" })).toBeEnabled());
  await user.click(screen.getByRole("button", { name: "Gửi yêu cầu" }));
  await waitFor(() => expect(keys).toHaveLength(2));
  expect(keys[1]).toBe(keys[0]);
  await waitFor(() => expect(screen.getByRole("button", { name: "Gửi yêu cầu" })).toBeEnabled());
  await user.type(screen.getByLabelText("Lời nhắn đến Trưởng nhóm"), " và TypeScript");
  await user.click(screen.getByRole("button", { name: "Gửi yêu cầu" }));
  await waitFor(() => expect(keys).toHaveLength(3));
  expect(keys[2]).not.toBe(keys[1]);
});
