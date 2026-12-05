import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { fixture, main, record, setup } from "@/features/teacher/realTeacherTestkit";
import { buildClass, buildEnrollment, envelope, envelopeError } from "@/test/classroomHandlers";

afterEach(() => vi.unstubAllEnvs());

describe("giảng viên quản lý vòng đời lớp và nhóm", () => {
  it.each(["CLOSED", "ARCHIVED"] as const)("khóa lưu trữ nhóm khi lớp %s", async (status) => {
    setup("/teacher/courses/class-1/teams", fixture({ classes: [buildClass({ status })] }));
    expect(await (await main()).findByRole("button", { name: /Lưu trữ nhóm/ })).toBeDisabled();
  });
  it("hỏi lại sau khi thiếu điều kiện và chỉ gửi force sau xác nhận với khóa mới", async () => {
    const data = fixture();
    let calls = 0;
    const seen = record("post", "/api/classroom/classes/class-1/lock-grouping/", () => {
      calls += 1;
      if (calls === 1) return envelopeError(409, "GROUPING_PRECONDITIONS_UNMET", "Thông báo không dùng để rẽ nhánh");
      Object.assign(data.classes[0], { version: 2, grouping_phase: "LOCKED" });
      return envelope(data.classes[0]);
    });
    setup("/teacher/courses/class-1/settings", data);
    const user = userEvent.setup();
    await user.click(await (await main()).findByRole("button", { name: "Chốt lập nhóm" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Chốt lập nhóm" }));
    const force = within(await screen.findByRole("dialog", { name: "Vẫn chốt nhóm khi chưa đủ điều kiện?" }));
    expect(seen).toHaveLength(1);
    expect(seen[0].body).toEqual({ version: 1 });
    await user.click(force.getByRole("button", { name: "Vẫn chốt nhóm" }));
    await waitFor(() => expect(seen).toHaveLength(2));
    expect(seen[1].body).toEqual({ version: 1, force: true });
    expect(seen[1].key).toBeTruthy();
    expect(seen[1].key).not.toBe(seen[0].key);
    expect(await screen.findByText("Đã chốt giai đoạn lập nhóm.")).toBeInTheDocument();
  });

  it("hủy xác nhận chốt bắt buộc không gửi yêu cầu thứ hai", async () => {
    const seen = record("post", "/api/classroom/classes/class-1/lock-grouping/", () => envelopeError(409, "GROUPING_PRECONDITIONS_UNMET", "Thiếu điều kiện"));
    setup("/teacher/courses/class-1/settings");
    const user = userEvent.setup();
    await user.click(await (await main()).findByRole("button", { name: "Chốt lập nhóm" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Chốt lập nhóm" }));
    const force = within(await screen.findByRole("dialog", { name: "Vẫn chốt nhóm khi chưa đủ điều kiện?" }));
    await user.click(force.getByRole("button", { name: "Hủy" }));
    expect(seen).toHaveLength(1);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("mở lại lập nhóm chấp nhận lý do một ký tự và gửi phiên bản đang hiển thị", async () => {
    const data = fixture({ classes: [buildClass({ version: 6, grouping_phase: "LOCKED" })] });
    const seen = record("post", "/api/classroom/classes/class-1/unlock-grouping/", () => {
      Object.assign(data.classes[0], { version: 7, grouping_phase: "FORMING" });
      return envelope(data.classes[0]);
    });
    setup("/teacher/courses/class-1/settings", data);
    const user = userEvent.setup();
    await user.click(await (await main()).findByRole("button", { name: "Mở lại lập nhóm" }));
    const dialog = within(await screen.findByRole("dialog"));
    await user.click(dialog.getByRole("button", { name: "Mở lại lập nhóm" }));
    expect(seen).toHaveLength(0);
    expect(await dialog.findByRole("alert")).toHaveTextContent("1 đến 500");
    await user.type(dialog.getByLabelText("Lý do"), "x");
    await user.click(dialog.getByRole("button", { name: "Mở lại lập nhóm" }));
    await waitFor(() => expect(seen).toHaveLength(1));
    expect(seen[0].body).toEqual({ version: 6, reason: "x" });
    expect(seen[0].key).toBeTruthy();
  });

  it("liệt kê sinh viên đã rời hoặc bị loại và khôi phục với lý do", async () => {
    const enrollment = buildEnrollment({ status: "REMOVED", profile: { display_name: "Lan", email: "lan@st.edu.vn" } });
    const seen = record("post", "/api/classroom/classes/class-1/enrollments/enr-1/reactivate/", () => { enrollment.status = "ACTIVE"; return envelope(enrollment); });
    setup("/teacher/courses/class-1/students", fixture({ enrollments: { "class-1": [enrollment] } }));
    const user = userEvent.setup();
    await user.click(await (await main()).findByRole("button", { name: "Khôi phục ghi danh Lan" }));
    const dialog = within(await screen.findByRole("dialog"));
    expect(dialog.getByText(/không tự động trở lại nhóm cũ/)).toBeInTheDocument();
    await user.type(dialog.getByLabelText("Lý do"), "Đi học lại");
    await user.click(dialog.getByRole("button", { name: "Khôi phục ghi danh" }));
    await waitFor(() => expect(seen).toHaveLength(1));
    expect(seen[0].body).toEqual({ reason: "Đi học lại" });
    expect(seen[0].key).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("button", { name: "Khôi phục ghi danh Lan" })).not.toBeInTheDocument());
  });

  it("lưu trữ nhóm từ danh sách với lý do và phiên bản nhóm", async () => {
    const seen = record("patch", "/api/classroom/groups/g1/", () => envelope({ status: "ARCHIVED" }));
    setup("/teacher/courses/class-1/teams");
    const user = userEvent.setup();
    await user.click(await (await main()).findByRole("button", { name: "Lưu trữ nhóm Nhóm 1" }));
    const dialog = within(await screen.findByRole("dialog"));
    await user.type(dialog.getByLabelText("Lý do"), "Giải thể nhóm");
    await user.click(dialog.getByRole("button", { name: "Lưu trữ nhóm" }));
    await waitFor(() => expect(seen).toHaveLength(1));
    expect(seen[0].body).toEqual({ version: 1, status: "ARCHIVED", reason: "Giải thể nhóm" });
    expect(seen[0].key).toBeTruthy();
  });

  it.each([
    [409, "VERSION_CONFLICT", "Dữ liệu đã thay đổi. Hãy xem lại dữ liệu mới rồi thử lại."],
    [409, "CLASS_NOT_OPEN", "Lớp không còn mở. Hãy mở lại lớp trước khi thực hiện thao tác này."],
    [403, "PERMISSION_DENIED", "Bạn không có quyền thực hiện thao tác này trong lớp."],
  ])("hiện thông báo an toàn khi lưu trữ bị từ chối %s %s", async (status, code, message) => {
    record("patch", "/api/classroom/groups/g1/", () => envelopeError(status as number, code as string, "Internal service traceback"));
    setup("/teacher/courses/class-1/teams");
    const user = userEvent.setup();
    await user.click(await (await main()).findByRole("button", { name: "Lưu trữ nhóm Nhóm 1" }));
    const dialog = within(await screen.findByRole("dialog"));
    await user.type(dialog.getByLabelText("Lý do"), "Giải thể");
    await user.click(dialog.getByRole("button", { name: "Lưu trữ nhóm" }));
    expect(await screen.findByText(message as string)).toBeInTheDocument();
    expect(screen.queryByText("Internal service traceback")).not.toBeInTheDocument();
  });
});
