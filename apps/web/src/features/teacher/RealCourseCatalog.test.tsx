import { screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fixture, main, setup } from "@/features/teacher/realTeacherTestkit";
import { TEACHER_ID } from "@/mocks/data/database";
import { buildCourse } from "@/test/classroomHandlers";

/** Môn học của giảng viên (xem, sửa, lưu trữ, mở lại) với Classroom thật mô phỏng, qua bảng route thật. */

afterEach(() => vi.unstubAllEnvs());

function catalog(overrides: Parameters<typeof fixture>[0] = {}) {
  return fixture({
    courses: [
      buildCourse({ id: "own", code: "SE100", name: "Đồ án phần mềm", created_by_id: TEACHER_ID }),
      buildCourse({ id: "other", code: "IT3090", name: "Cơ sở dữ liệu", created_by_id: "someone-else" }),
      buildCourse({ id: "old", code: "SE050", name: "Nhập môn", created_by_id: TEACHER_ID, archived_at: "2026-01-01T00:00:00Z" }),
    ],
    courseWrites: [],
    ...overrides,
  });
}

async function openCatalog(user: UserEvent) {
  await user.click(await (await main()).findByRole("button", { name: "Quản lý môn học" }));
  return within(await screen.findByRole("dialog"));
}

describe("Real Teacher — course catalog", () => {
  it("lists every course, marks archived ones and offers actions only on the teacher's own courses", async () => {
    const user = userEvent.setup();
    setup("/teacher/courses", catalog());
    const dialog = await openCatalog(user);
    expect(await dialog.findByText("Cơ sở dữ liệu")).toBeInTheDocument();
    expect(dialog.getByText("Đã lưu trữ")).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "Sửa môn SE100" })).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "Mở lại môn SE050" })).toBeInTheDocument();
    expect(dialog.queryByRole("button", { name: "Sửa môn IT3090" })).not.toBeInTheDocument();
    expect(dialog.queryByRole("button", { name: "Lưu trữ môn IT3090" })).not.toBeInTheDocument();
  });

  it("sends only the changed field with an idempotency key and shows the saved name", async () => {
    const user = userEvent.setup();
    const data = catalog();
    setup("/teacher/courses", data);
    const dialog = await openCatalog(user);
    await user.click(await dialog.findByRole("button", { name: "Sửa môn SE100" }));
    const name = dialog.getByLabelText("Tên môn");
    await user.clear(name);
    await user.type(name, "Đồ án chuyên ngành");
    await user.click(dialog.getByRole("button", { name: "Lưu" }));
    expect(await dialog.findByText("Đồ án chuyên ngành")).toBeInTheDocument();
    expect(data.courseWrites).toHaveLength(1);
    expect(data.courseWrites?.[0]).toMatchObject({ action: "PATCH", courseId: "own", body: { name: "Đồ án chuyên ngành" } });
    expect(data.courseWrites?.[0].body).not.toHaveProperty("code");
    expect(data.courseWrites?.[0].key).toBeTruthy();
  });

  it("does not call Classroom when the name is empty", async () => {
    const user = userEvent.setup();
    const data = catalog();
    setup("/teacher/courses", data);
    const dialog = await openCatalog(user);
    await user.click(await dialog.findByRole("button", { name: "Sửa môn SE100" }));
    await user.clear(dialog.getByLabelText("Tên môn"));
    await user.click(dialog.getByRole("button", { name: "Lưu" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("Tên môn cần từ 1 đến 200 ký tự.");
    expect(data.courseWrites).toHaveLength(0);
  });

  it("archives a course, then reopens it", async () => {
    const user = userEvent.setup();
    const data = catalog();
    setup("/teacher/courses", data);
    const dialog = await openCatalog(user);
    await user.click(await dialog.findByRole("button", { name: "Lưu trữ môn SE100" }));
    await user.click(await dialog.findByRole("button", { name: "Mở lại môn SE100" }));
    expect(data.courseWrites?.map((write) => [write.action, write.courseId])).toEqual([
      ["ARCHIVE", "own"],
      ["UNARCHIVE", "own"],
    ]);
    expect(data.courseWrites?.every((write) => write.key)).toBe(true);
  });

  it("explains in Vietnamese when Classroom refuses to change a course the teacher did not create", async () => {
    const user = userEvent.setup();
    setup("/teacher/courses", catalog({ courseWriteError: { status: 403, code: "PERMISSION_DENIED", message: "forbidden" } }));
    const dialog = await openCatalog(user);
    await user.click(await dialog.findByRole("button", { name: "Lưu trữ môn SE100" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("Bạn chỉ quản lý được môn học do mình tạo.");
    expect(dialog.queryByText("forbidden")).not.toBeInTheDocument();
  });

  it("offers retry when the course list cannot be loaded", async () => {
    const user = userEvent.setup();
    setup(
      "/teacher/courses",
      catalog(),
      http.get("/api/classroom/courses/", () => HttpResponse.json({ success: false }, { status: 500 })),
    );
    const dialog = await openCatalog(user);
    expect(await dialog.findByText("Không tải được danh sách môn học.")).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "Thử lại" })).toBeInTheDocument();
  });

  it("keeps archived courses out of the course picker when creating a class", async () => {
    const user = userEvent.setup();
    setup("/teacher/courses", catalog());
    await user.click(await (await main()).findByRole("button", { name: "Tạo lớp" }));
    const dialog = within(await screen.findByRole("dialog"));
    expect(await dialog.findByRole("option", { name: /SE100/ })).toBeInTheDocument();
    expect(dialog.queryByRole("option", { name: /SE050/ })).not.toBeInTheDocument();
  });
});
