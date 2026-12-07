import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { toast } from "sonner";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Component as CourseTeamRoute } from "@/features/courses/routes/CourseTeamRoute";
import { LEADER_ID, MEMBER_ID } from "@/mocks/data/database";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import {
  buildClass,
  buildCourse,
  buildGroup,
  buildMember,
  buildMyGroupDto,
  classroomHandlers,
  envelope,
  envelopeError,
  type ClassroomFixture,
} from "@/test/classroomHandlers";
import { leaderTestSession, memberTestSession, renderApp } from "@/test/render";

// Thông báo (sonner) nằm ngoài cây React nên không tự dọn giữa các test.
afterEach(() => {
  toast.dismiss();
});

const routes = [{ path: "/courses/:courseId", element: <CourseTeamRoute /> }];
const future = () => new Date(Date.now() + 86_400_000).toISOString();

function teamFixture(overrides: Partial<ClassroomFixture> = {}): ClassroomFixture {
  return {
    classes: [buildClass()],
    courses: [buildCourse()],
    groups: { "class-1": [buildGroup({ source_version: 3, invite_expires_at: null })] },
    members: {
      "group-1": [
        buildMember({ id: "m1", user_id: LEADER_ID, role: "LEADER", profile: { display_name: "Trưởng Nhóm" } }),
        buildMember({ id: "m2", user_id: MEMBER_ID, role: "MEMBER", profile: { display_name: "Bạn Thành Viên" } }),
      ],
    },
    ...overrides,
  };
}

function setup(fixture: ClassroomFixture, session = leaderTestSession, ...overrides: Parameters<typeof server.use>) {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom");
  server.use(...overrides, ...classroomHandlers(fixture), ...createAuthHandlers("default", createMemoryRepository("default")));
  return renderApp(<CourseTeamRoute />, { route: "/courses/class-1", session, routes });
}

interface Call {
  key: string | null;
  body: unknown;
}

function record(path: string, calls: Call[], respond = () => envelope(buildGroup())) {
  return http.post(path, async ({ request }) => {
    calls.push({ key: request.headers.get("Idempotency-Key"), body: await request.json() });
    return respond();
  });
}

describe("create group", () => {
  it("posts class_id and the trimmed name with an Idempotency-Key", async () => {
    const calls: Call[] = [];
    const user = userEvent.setup();
    setup({ classes: [buildClass()], courses: [buildCourse()] }, leaderTestSession, record("/api/classroom/groups/", calls));

    await user.click(await screen.findByRole("button", { name: /Tạo nhóm mới/ }));
    await user.type(await screen.findByLabelText("Tên nhóm"), "  Team Alpha ");
    expect(screen.queryByLabelText(/Sĩ số tối đa/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Tạo nhóm" }));

    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].body).toEqual({ class_id: "class-1", name: "Team Alpha" });
    expect(calls[0].key).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("shows the field error from the server and keeps the dialog open", async () => {
    const user = userEvent.setup();
    setup(
      { classes: [buildClass()], courses: [buildCourse()] },
      leaderTestSession,
      http.post("/api/classroom/groups/", () =>
        Response.json({ success: false, message: "Dữ liệu không hợp lệ", data: null, meta: null, error: { code: "VALIDATION_ERROR", details: [{ field: "name", issue: "Tên nhóm đã tồn tại." }] } }, { status: 400 })),
    );
    await user.click(await screen.findByRole("button", { name: /Tạo nhóm mới/ }));
    await user.type(await screen.findByLabelText("Tên nhóm"), "Trùng");
    await user.click(screen.getByRole("button", { name: "Tạo nhóm" }));

    expect(await screen.findByText("Tên nhóm đã tồn tại.")).toBeInTheDocument();
    expect(screen.getByLabelText("Tên nhóm")).toBeInTheDocument();
  });

  it("disables creation when grouping is locked", async () => {
    setup({ classes: [buildClass({ grouping_phase: "LOCKED" })], courses: [buildCourse()] });
    expect(await screen.findByRole("button", { name: /Tạo nhóm mới/ })).toBeDisabled();
  });
});

describe("join group by code", () => {
  it("sends the trimmed code and shows the server message for an expired code", async () => {
    const calls: Call[] = [];
    const user = userEvent.setup();
    setup(
      { classes: [buildClass()], courses: [buildCourse()] },
      leaderTestSession,
      http.post("/api/classroom/groups/join/", async ({ request }) => {
        calls.push({ key: request.headers.get("Idempotency-Key"), body: await request.json() });
        return envelopeError(409, "ACCESS_CODE_EXPIRED", "Mã mời nhóm không còn hiệu lực. Hãy xin mã mới.");
      }),
    );
    await user.click(await screen.findByRole("button", { name: /Tham gia nhóm bằng mã/ }));
    await user.type(await screen.findByLabelText("Mã mời nhóm"), " CODE1 ");
    await user.click(screen.getByRole("button", { name: "Tham gia" }));

    expect(await screen.findByText(/Mã mời nhóm không còn hiệu lực/)).toBeInTheDocument();
    expect(calls[0].body).toEqual({ code: "CODE1" });
    expect(calls[0].key).toMatch(/^[0-9a-f-]{36}$/);
  });
});

describe("invite code", () => {
  it("shows the raw code once with a one-time warning, using the current group version", async () => {
    const calls: Call[] = [];
    const user = userEvent.setup();
    setup(
      teamFixture(),
      leaderTestSession,
      record("/api/classroom/groups/group-1/invite-code/", calls, () =>
        envelope({ id: "group-1", version: 4, code: "SECRET99", expires_at: future(), enabled: true })),
    );
    expect(await screen.findByText("Mã mời đang tắt hoặc đã hết hạn.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Bật mã mời" }));

    expect(await screen.findByText("SECRET99")).toBeInTheDocument();
    expect(screen.getByText(/Mã chỉ hiển thị một lần/)).toBeInTheDocument();
    expect(calls[0].body).toEqual({ version: 3, enabled: true });
  });

  it("offers to disable an active code and never shows a code it was not just given", async () => {
    const calls: Call[] = [];
    const user = userEvent.setup();
    setup(
      teamFixture({ groups: { "class-1": [buildGroup({ source_version: 3, invite_expires_at: future() })] } }),
      leaderTestSession,
      record("/api/classroom/groups/group-1/invite-code/", calls, () => envelope({ id: "group-1", version: 4, expires_at: null, enabled: false })),
    );
    expect(await screen.findByText(/Mã đang bật, hết hạn/)).toBeInTheDocument();
    expect(screen.queryByText(/Mã chỉ hiển thị một lần/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Tắt mã" }));

    await waitFor(() => expect(calls[0].body).toEqual({ version: 3, enabled: false }));
  });

  it("is hidden for non-leaders", async () => {
    setup(teamFixture(), memberTestSession);
    await screen.findByText("Bạn Thành Viên");
    expect(screen.queryByText("Mã mời nhóm")).not.toBeInTheDocument();
  });
});

describe("leave group", () => {
  it("asks for a reason, then posts version and reason", async () => {
    const calls: Call[] = [];
    const user = userEvent.setup();
    setup(teamFixture(), memberTestSession, record("/api/classroom/groups/group-1/leave/", calls));
    await user.click(await screen.findByRole("button", { name: "Rời nhóm" }));

    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Rời nhóm" }));
    expect(await within(dialog).findByRole("alert")).toBeInTheDocument();
    expect(calls).toHaveLength(0);

    await user.type(within(dialog).getByLabelText("Lý do"), "Chuyển sang nhóm khác");
    await user.click(within(dialog).getByRole("button", { name: "Rời nhóm" }));

    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].body).toEqual({ version: 3, reason: "Chuyển sang nhóm khác" });
    expect(calls[0].key).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("is disabled for the leader, who must transfer leadership first", async () => {
    setup(teamFixture());
    expect(await screen.findByRole("button", { name: "Rời nhóm" })).toBeDisabled();
    // Với nhóm còn thành viên khác, không có lối tắt giải thể nhóm.
    expect(screen.queryByRole("button", { name: "Giải thể nhóm" })).not.toBeInTheDocument();
  });

  it("on a version conflict shows the stale-data message and refetches the group", async () => {
    let fetches = 0;
    const user = userEvent.setup();
    setup(
      teamFixture(),
      memberTestSession,
      http.get("/api/classroom/classes/class-1/my-group/", () => {
        fetches += 1;
        return envelope(
          buildMyGroupDto({
            source_version: 3,
            my_role: "MEMBER",
            leader_id: LEADER_ID,
            member_count: 2,
            members: teamFixture().members!["group-1"],
          }),
        );
      }),
      http.post("/api/classroom/groups/group-1/leave/", () => envelopeError(409, "VERSION_CONFLICT", "Nhóm học tập đã thay đổi. Vui lòng tải lại dữ liệu.")),
    );
    await user.click(await screen.findByRole("button", { name: "Rời nhóm" }));
    await user.type(await screen.findByLabelText("Lý do"), "Đổi nhóm");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Rời nhóm" }));

    expect(await screen.findByText("Dữ liệu nhóm đã thay đổi, hãy thử lại.")).toBeInTheDocument();
    await waitFor(() => expect(fetches).toBeGreaterThan(1));
  });

  it("explains when grouping is locked", async () => {
    const user = userEvent.setup();
    setup(
      teamFixture(),
      memberTestSession,
      http.post("/api/classroom/groups/group-1/leave/", () => envelopeError(409, "GROUPING_LOCKED", "Lớp đã chốt nhóm; hãy liên hệ giảng viên phụ trách.")),
    );
    await user.click(await screen.findByRole("button", { name: "Rời nhóm" }));
    await user.type(await screen.findByLabelText("Lý do"), "Đổi nhóm");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Rời nhóm" }));

    expect(await screen.findByText("Lớp đã chốt nhóm. Hãy liên hệ giảng viên phụ trách nếu cần thay đổi.")).toBeInTheDocument();
  });
});

describe("dissolve group", () => {
  function soleLeaderFixture(): ClassroomFixture {
    return teamFixture({
      members: {
        "group-1": [buildMember({ id: "m1", user_id: LEADER_ID, role: "LEADER", profile: { display_name: "Trưởng Nhóm" } })],
      },
    });
  }

  it("offers dissolving instead of leaving only to a leader with no other active member", async () => {
    setup(soleLeaderFixture());
    expect(await screen.findByRole("button", { name: "Giải thể nhóm" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Rời nhóm" })).not.toBeInTheDocument();
  });

  it("does not offer dissolving to a regular member", async () => {
    setup(teamFixture(), memberTestSession);
    expect(await screen.findByRole("button", { name: "Rời nhóm" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Giải thể nhóm" })).not.toBeInTheDocument();
  });

  it("explains the consequence, needs a reason, and sends dissolve_if_sole_member only after confirming", async () => {
    const calls: Call[] = [];
    const user = userEvent.setup();
    setup(soleLeaderFixture(), leaderTestSession, record("/api/classroom/groups/group-1/leave/", calls));
    await user.click(await screen.findByRole("button", { name: "Giải thể nhóm" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/thành viên duy nhất của nhóm/)).toBeInTheDocument();
    expect(within(dialog).getByText(/không thể hoàn tác/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Giải thể nhóm" }));
    expect(await within(dialog).findByRole("alert")).toBeInTheDocument();
    expect(calls).toHaveLength(0);

    await user.type(within(dialog).getByLabelText("Lý do"), "Nhóm không còn hoạt động");
    await user.click(within(dialog).getByRole("button", { name: "Giải thể nhóm" }));

    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].body).toEqual({ version: 3, reason: "Nhóm không còn hoạt động", dissolve_if_sole_member: true });
    expect(calls[0].key).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("sends nothing when the confirmation is cancelled", async () => {
    const calls: Call[] = [];
    const user = userEvent.setup();
    setup(soleLeaderFixture(), leaderTestSession, record("/api/classroom/groups/group-1/leave/", calls));
    await user.click(await screen.findByRole("button", { name: "Giải thể nhóm" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Hủy" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls).toHaveLength(0);
  });

  it("returns to the no-group screen after success and tells the leader the group is dissolved", async () => {
    const fixture = soleLeaderFixture();
    const user = userEvent.setup();
    setup(
      fixture,
      leaderTestSession,
      http.post("/api/classroom/groups/group-1/leave/", () => {
        fixture.members!["group-1"] = fixture.members!["group-1"].map((member) => ({ ...member, status: "LEFT" }));
        return envelope(buildGroup({ status: "ARCHIVED" }));
      }),
    );
    await user.click(await screen.findByRole("button", { name: "Giải thể nhóm" }));
    await user.type(await screen.findByLabelText("Lý do"), "Nhóm không còn hoạt động");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Giải thể nhóm" }));

    expect(await screen.findByText("Đã giải thể nhóm.")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Tạo nhóm mới/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Giải thể nhóm" })).not.toBeInTheDocument();
  });

  it("on a version conflict shows the stale-data message, refetches, and does not claim success", async () => {
    let fetches = 0;
    const user = userEvent.setup();
    setup(
      soleLeaderFixture(),
      leaderTestSession,
      http.get("/api/classroom/classes/class-1/my-group/", () => {
        fetches += 1;
        return envelope(
          buildMyGroupDto({
            source_version: 3,
            my_role: "LEADER",
            leader_id: LEADER_ID,
            member_count: 1,
            members: soleLeaderFixture().members!["group-1"],
          }),
        );
      }),
      http.post("/api/classroom/groups/group-1/leave/", () => envelopeError(409, "VERSION_CONFLICT", "Nhóm học tập đã thay đổi. Vui lòng tải lại dữ liệu.")),
    );
    await user.click(await screen.findByRole("button", { name: "Giải thể nhóm" }));
    await user.type(await screen.findByLabelText("Lý do"), "Nhóm không còn hoạt động");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Giải thể nhóm" }));

    expect(await screen.findByText("Dữ liệu nhóm đã thay đổi, hãy thử lại.")).toBeInTheDocument();
    await waitFor(() => expect(fetches).toBeGreaterThan(1));
    expect(screen.queryByText("Đã giải thể nhóm.")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Giải thể nhóm" })).toBeInTheDocument();
  });

  it("asks the leader to transfer leadership when someone joined before the dissolve was confirmed", async () => {
    const user = userEvent.setup();
    setup(
      soleLeaderFixture(),
      leaderTestSession,
      http.post("/api/classroom/groups/group-1/leave/", () =>
        envelopeError(409, "LEADER_SUCCESSOR_REQUIRED", "Hãy chuyển quyền trưởng nhóm trước khi rời hoặc loại thành viên này."),
      ),
    );
    await user.click(await screen.findByRole("button", { name: "Giải thể nhóm" }));
    await user.type(await screen.findByLabelText("Lý do"), "Nhóm không còn hoạt động");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Giải thể nhóm" }));

    expect(await screen.findByText(/Hãy chuyển quyền Trưởng nhóm cho một thành viên trước khi rời nhóm/)).toBeInTheDocument();
    expect(screen.queryByText("Đã giải thể nhóm.")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Giải thể nhóm" })).toBeInTheDocument();
  });
});

describe("leader member management", () => {
  it("transfers leadership to the chosen member with user_id and reason", async () => {
    const calls: Call[] = [];
    const user = userEvent.setup();
    setup(teamFixture(), leaderTestSession, record("/api/classroom/groups/group-1/transfer-leader/", calls));
    await user.click(await screen.findByRole("button", { name: "Chuyển quyền" }));
    await user.type(await screen.findByLabelText("Lý do"), "Bàn giao công việc");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Chuyển quyền" }));

    await waitFor(() => expect(calls[0]?.body).toEqual({ version: 3, reason: "Bàn giao công việc", user_id: MEMBER_ID }));
  });

  it("removes the chosen member", async () => {
    const calls: Call[] = [];
    const user = userEvent.setup();
    setup(teamFixture(), leaderTestSession, record("/api/classroom/groups/group-1/remove-member/", calls));
    await user.click(await screen.findByRole("button", { name: "Loại" }));
    await user.type(await screen.findByLabelText("Lý do"), "Không hoạt động");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Loại khỏi nhóm" }));

    await waitFor(() => expect(calls[0]?.body).toEqual({ version: 3, reason: "Không hoạt động", user_id: MEMBER_ID }));
  });

  it("shows no management buttons to a regular member, and none on the leader's own row", async () => {
    setup(teamFixture(), memberTestSession);
    await screen.findByText("Bạn Thành Viên");
    expect(screen.queryByRole("button", { name: "Chuyển quyền" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Loại" })).not.toBeInTheDocument();
  });

  it("does not offer actions on rows of the leader themself", async () => {
    setup({ ...teamFixture(), members: { "group-1": [buildMember({ user_id: LEADER_ID, role: "LEADER" })] } });
    await screen.findByText("Nguyễn Văn An");
    expect(screen.queryByRole("button", { name: "Loại" })).not.toBeInTheDocument();
  });
});
