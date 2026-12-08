import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LifecycleReasonDialog } from "@/features/teacher/components/LifecycleReasonDialog";

function mount(pending = false) {
  const onConfirm = vi.fn();
  const onClose = vi.fn();
  render(<LifecycleReasonDialog title="Mở lại lập nhóm?" description="Tiếp tục lập nhóm." confirmLabel="Đồng ý" pending={pending} onConfirm={onConfirm} onClose={onClose} />);
  return { onConfirm, onClose };
}

describe("lý do thay đổi vòng đời", () => {
  it.each(["", "   ", "x".repeat(501)])("không gửi lý do trống hoặc quá 500 ký tự", async (reason) => {
    const { onConfirm } = mount();
    fireEvent.change(screen.getByLabelText("Lý do"), { target: { value: reason } });
    await userEvent.click(screen.getByRole("button", { name: "Đồng ý" }));
    expect(onConfirm).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("1 đến 500");
  });

  it.each(["x", "x".repeat(500)])("chấp nhận biên độ dài và bỏ khoảng trắng đầu cuối", async (reason) => {
    const { onConfirm } = mount();
    fireEvent.change(screen.getByLabelText("Lý do"), { target: { value: ` ${reason} ` } });
    await userEvent.click(screen.getByRole("button", { name: "Đồng ý" }));
    expect(onConfirm).toHaveBeenCalledWith(reason, expect.any(String));
  });

  it("reuses the key for an unchanged retry and renews it after the reason changes", async () => {
    const { onConfirm } = mount();
    const reason = screen.getByLabelText("Lý do");
    const submit = screen.getByRole("button", { name: "Đồng ý" });
    fireEvent.change(reason, { target: { value: "Sửa phân nhóm" } });
    await userEvent.click(submit);
    await userEvent.click(submit);
    expect(onConfirm.mock.calls[1][1]).toBe(onConfirm.mock.calls[0][1]);
    fireEvent.change(reason, { target: { value: "Thêm sinh viên mới" } });
    await userEvent.click(submit);
    expect(onConfirm.mock.calls[2][1]).not.toBe(onConfirm.mock.calls[0][1]);
  });

  it("khóa gửi và đóng hộp thoại khi lệnh đang chạy", async () => {
    const { onConfirm, onClose } = mount(true);
    expect(screen.getByLabelText("Lý do")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Đang xử lý…" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Hủy" })).toBeDisabled();
    await userEvent.keyboard("{Escape}");
    expect(onConfirm).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  });
});
