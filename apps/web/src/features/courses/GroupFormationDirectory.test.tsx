import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it, vi } from "vitest";
import { GroupFormationDirectory } from "@/features/courses/components/GroupFormationDirectory";
import { listOpenGroups, listUnassignedStudents } from "@/lib/api/classroom/groupFormationEndpoints";
import { createApiClient } from "@/lib/api/client";
import { server } from "@/mocks/server";
import { envelope, envelopeError } from "@/test/classroomHandlers";
import { buildGroupFormationFixture } from "@/test/groupFormationFixtures";
import { createGroupFormationHandlers } from "@/test/groupFormationHandlers";
import { renderApp } from "@/test/render";
const client = createApiClient({ baseUrl: "http://localhost", getAccessToken: () => "token", onUnauthorized: () => undefined });

describe("recruiting group directory", () => {
  it("loads public group and student fields without inventing student skills", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom");
    server.use(...createGroupFormationHandlers(buildGroupFormationFixture()));
    renderApp(<GroupFormationDirectory classId="class-1" canJoin />);
    expect(await screen.findByText("Nhóm Alpha")).toBeInTheDocument();
    expect(await screen.findByText("Bạn An · SV001")).toBeInTheDocument();
    expect(screen.queryByText(/Kỹ năng:/)).not.toBeInTheDocument();
  });
  it("disables joining with an explanation once the class has locked grouping", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom");
    server.use(...createGroupFormationHandlers(buildGroupFormationFixture()));
    renderApp(<GroupFormationDirectory classId="class-1" canJoin={false} />);
    const join = await screen.findByRole("button", { name: "Xin gia nhập" });
    expect(join).toBeDisabled();
    expect(join).toHaveAttribute("title", expect.stringContaining("Lớp đã chốt lập nhóm"));
  });
  it("sends search and skill as server filters and filters students locally", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom");
    const requests: URL[] = [];
    server.use(http.get("/api/classroom/classes/class-1/open-groups/", ({ request }) => { requests.push(new URL(request.url)); return envelope([]); }), ...createGroupFormationHandlers(buildGroupFormationFixture()));
    const user = userEvent.setup(); renderApp(<GroupFormationDirectory classId="class-1" canJoin />);
    await user.type(screen.getByLabelText("Tên nhóm hoặc ghi chú tuyển"), "Alpha");
    await user.type(screen.getByLabelText("Kỹ năng cần tuyển"), "React");
    await user.click(screen.getByRole("button", { name: "Tìm nhóm" }));
    await waitFor(() => expect(requests.some((url) => url.searchParams.get("search") === "Alpha" && url.searchParams.get("skill") === "React")).toBe(true));
    await user.type(screen.getByLabelText("Tìm theo tên hoặc MSSV"), "không tồn tại");
    expect(await screen.findByText("Không có sinh viên chưa có nhóm phù hợp.")).toBeInTheDocument();
  });
  it("keeps student directory visible when recruiting groups fail", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom");
    server.use(http.get("/api/classroom/classes/class-1/open-groups/", () => envelopeError(403, "PERMISSION_DENIED", "internal")), ...createGroupFormationHandlers(buildGroupFormationFixture()));
    renderApp(<GroupFormationDirectory classId="class-1" canJoin />);
    expect(await screen.findByText("Bạn An · SV001")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Thử lại" })).toBeInTheDocument();
    expect(screen.queryByText("internal")).not.toBeInTheDocument();
  });
  it("collects every cursor page for groups and unassigned students", async () => {
    const seen: string[] = [];
    server.use(...["open-groups", "unassigned-students"].map((path) => http.get(`/api/classroom/classes/class-1/${path}/`, ({ request }) => {
      const cursor = new URL(request.url).searchParams.get("cursor"); seen.push(`${path}:${cursor}`);
      return envelope([{ id: cursor ?? "first" }], { hasNext: !cursor, nextCursor: cursor ? null : "next" });
    })));
    expect(await listOpenGroups(client, "class-1")).toHaveLength(2);
    expect(await listUnassignedStudents(client, "class-1")).toHaveLength(2);
    expect(seen).toContain("open-groups:next"); expect(seen).toContain("unassigned-students:next");
  });
});
