import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it, vi } from "vitest";
import { GroupTopicSection } from "@/features/courses/components/GroupTopicSection";
import { getGroupTopic, reviewGroupTopic, saveGroupTopic, submitGroupTopic, topicStatus } from "@/lib/api/classroom/groupFormationEndpoints";
import { createApiClient } from "@/lib/api/client";
import { server } from "@/mocks/server";
import { envelope, envelopeError } from "@/test/classroomHandlers";
import { buildGroupFormationFixture, buildTopic } from "@/test/groupFormationFixtures";
import { createGroupFormationHandlers } from "@/test/groupFormationHandlers";
import { renderApp, teacherTestSession } from "@/test/render";
const client = createApiClient({ baseUrl: "http://localhost", getAccessToken: () => "token", onUnauthorized: () => undefined });

describe("group topic lifecycle", () => {
  it("treats a successful null topic as not yet drafted", async () => {
    server.use(...createGroupFormationHandlers(buildGroupFormationFixture())); expect(await getGroupTopic(client, "group-1")).toBeNull();
  });
  it("lets a leader save a draft and submit its latest version", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); const fixture = buildGroupFormationFixture({ actor: "leader" }); server.use(...createGroupFormationHandlers(fixture)); const user = userEvent.setup();
    renderApp(<GroupTopicSection groupId="group-1" mode="leader" />);
    await user.type(await screen.findByLabelText("Tên đề tài"), "Ứng dụng quản lý lớp"); await user.type(screen.getByLabelText("Tóm tắt đề tài"), "Hỗ trợ sinh viên");
    await user.click(screen.getByRole("button", { name: "Lưu bản nháp" }));
    await user.click(await screen.findByRole("button", { name: "Nộp đề tài đã lưu" }));
    await waitFor(() => expect(fixture.topics["group-1"]).toMatchObject({ status: "PENDING", version: 2 }));
    expect(await screen.findByText("ĐANG CHỜ DUYỆT")).toBeInTheDocument(); expect(screen.queryByRole("button", { name: "Lưu bản nháp" })).not.toBeInTheDocument();
  });
  it("does not show drafting or review controls to a member", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); server.use(...createGroupFormationHandlers(buildGroupFormationFixture({ topics: { "group-1": buildTopic({ status: "PENDING" }) } })));
    renderApp(<GroupTopicSection groupId="group-1" mode="member" />); expect(await screen.findByText("ĐANG CHỜ DUYỆT")).toBeInTheDocument(); expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
  it("requires teacher feedback for revision and displays the saved result", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); const fixture = buildGroupFormationFixture({ actor: "teacher", topics: { "group-1": buildTopic({ status: "PENDING" }) } }); server.use(...createGroupFormationHandlers(fixture)); const user = userEvent.setup();
    renderApp(<GroupTopicSection groupId="group-1" mode="teacher" />, { session: teacherTestSession });
    await user.selectOptions(await screen.findByLabelText("Kết quả xét duyệt"), "REVISION_REQUESTED"); expect(screen.getByLabelText("Phản hồi cho nhóm")).toBeRequired();
    await user.type(screen.getByLabelText("Phản hồi cho nhóm"), "Làm rõ phạm vi"); await user.click(screen.getByRole("button", { name: "Lưu kết quả xét duyệt" }));
    await waitFor(() => expect(fixture.topics["group-1"]).toMatchObject({ status: "REVISION_REQUESTED", teacher_feedback: "Làm rõ phạm vi", version: 2 }));
    expect(await screen.findByText("CẦN CHỈNH SỬA LẠI")).toBeInTheDocument();
  });
  it.each(["REVISION_REQUESTED", "REJECTED"] as const)("lets a leader revise %s back to a draft", async (status) => {
    const fixture = buildGroupFormationFixture({ actor: "leader", topics: { "group-1": buildTopic({ status, version: 4 }) } }); server.use(...createGroupFormationHandlers(fixture));
    expect(await saveGroupTopic(client, "group-1", { version: 4, title: "Sửa đề tài", summary: "Nội dung mới", objectives: "" })).toMatchObject({ version: 5, status: "DRAFT" });
  });
  it("uses no idempotency header for draft PUT and sends it for submit and review", async () => {
    const seen: { method: string; key: string | null; body: unknown }[] = [];
    const capture = async (request: Request) => { seen.push({ method: request.method, key: request.headers.get("Idempotency-Key"), body: await request.json() }); return envelope(buildTopic()); };
    server.use(http.put("/api/classroom/groups/group-1/topic/", ({ request }) => capture(request)), http.post("/api/classroom/groups/group-1/topic/submit/", ({ request }) => capture(request)), http.post("/api/classroom/groups/group-1/topic/review/", ({ request }) => capture(request)));
    await saveGroupTopic(client, "group-1", { title: "A", summary: "B", objectives: "C" }); await submitGroupTopic(client, "group-1", { version: 1, idempotencyKey: "submit-key" }); await reviewGroupTopic(client, "group-1", { version: 2, decision: "APPROVED", feedback: "", idempotencyKey: "review-key" });
    expect(seen.map((item) => item.key)).toEqual([null, "submit-key", "review-key"]); expect(seen[2].body).toEqual({ version: 2, decision: "APPROVED", feedback: "" });
  });
  it("reloads the topic and keeps a safe error on version conflict", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom"); let reads = 0;
    server.use(http.get("/api/classroom/groups/group-1/topic/", () => { reads++; return envelope(buildTopic()); }), http.post("/api/classroom/groups/group-1/topic/submit/", () => envelopeError(409, "VERSION_CONFLICT", "internal")));
    const user = userEvent.setup(); renderApp(<GroupTopicSection groupId="group-1" mode="leader" />); await user.click(await screen.findByRole("button", { name: "Nộp đề tài đã lưu" }));
    await waitFor(() => expect(reads).toBeGreaterThan(1)); expect(screen.queryByText("internal")).not.toBeInTheDocument();
  });
  it("maps every backend status onto the existing presentation states", () => {
    expect(topicStatus).toEqual({ DRAFT: "draft", PENDING: "under_review", APPROVED: "approved", REVISION_REQUESTED: "revision_required", REJECTED: "rejected" });
  });
  it("does not permit a student to review through the endpoint", async () => {
    server.use(...createGroupFormationHandlers(buildGroupFormationFixture({ topics: { "group-1": buildTopic({ status: "PENDING" }) } })));
    await expect(reviewGroupTopic(client, "group-1", { version: 1, decision: "APPROVED", feedback: "", idempotencyKey: "key" })).rejects.toMatchObject({ status: 403 });
  });
});

it("keeps the topic submit key while retrying the same saved version", async () => {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom");
  const keys: (string | null)[] = [];
  server.use(http.get("/api/classroom/groups/group-1/topic/", () => envelope(buildTopic())), http.post("/api/classroom/groups/group-1/topic/submit/", ({ request }) => {
    keys.push(request.headers.get("Idempotency-Key"));
    return envelopeError(503, "UNAVAILABLE", "Không thể gửi.");
  }));
  const user = userEvent.setup();
  renderApp(<GroupTopicSection groupId="group-1" mode="leader" />);
  await user.click(await screen.findByRole("button", { name: "Nộp đề tài đã lưu" }));
  await waitFor(() => expect(keys).toHaveLength(1));
  await waitFor(() => expect(screen.getByRole("button", { name: "Nộp đề tài đã lưu" })).toBeEnabled());
  await user.click(screen.getByRole("button", { name: "Nộp đề tài đã lưu" }));
  await waitFor(() => expect(keys).toHaveLength(2));
  expect(keys[0]).toMatch(/^[0-9a-f-]{36}$/);
  expect(keys[1]).toBe(keys[0]);
});
