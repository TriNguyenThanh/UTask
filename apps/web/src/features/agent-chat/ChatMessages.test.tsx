import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ChatMessages, type ChatMessagesProps } from "./ChatMessages";
function setup(extra: Partial<ChatMessagesProps> = {}) {
  const props: ChatMessagesProps = {
    entries: [],
    onPrompt: vi.fn(),
    onRevise: vi.fn(),
    onReload: vi.fn(),
    busyPlanId: null,
    disabled: false,
    now: Date.now(),
    ...extra,
  };
  return { ...render(<ChatMessages {...props} />), props };
}
describe("ChatMessages", () => {
  it("prefills a neutral empty prompt", async () => {
    const { props } = setup();
    expect(
      screen.getByText("Tôi có thể giúp gì cho dự án?"),
    ).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Tóm tắt tiến độ" }),
    );
    expect(props.onPrompt).toHaveBeenCalledWith(
      "Tóm tắt tiến độ dự án và những công việc đang bị chặn.",
    );
    expect(props.onRevise).not.toHaveBeenCalled();
  });
  it("prefills clarification label cleanly without exposing internal option values", async () => {
    const taskId = "bbbbbbbb-1111-4111-8111-111111111111";
    const { props } = setup({
      entityLabels: {
        states: {},
        sprints: {},
        tasks: { [taskId]: "UTASK-9 — Kiểm tra giao diện" },
        members: {},
      },
      entries: [
        {
          id: "one",
          role: "assistant",
          text: `Bạn muốn chọn ai cho công việc ${taskId}?`,
          result: {
            kind: "clarification",
            message: "Chọn",
            questions: [
              {
                question: `Thành viên phụ trách ${taskId}`,
                options: [{ label: "Nguyễn An", value: "member-1" }],
              },
            ],
          },
        },
      ],
    });
    expect(screen.queryByText(new RegExp(taskId, "i"))).not.toBeInTheDocument();
    expect(
      screen.getAllByText(/UTASK-9 — Kiểm tra giao diện/),
    ).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Nguyễn An" }));
    expect(props.onPrompt).toHaveBeenCalledWith('Chọn "Nguyễn An".');
  });
  it("renders malicious text safely and sources without internal versions", () => {
    const { container } = setup({
      entries: [
        {
          id: "one",
          role: "assistant",
          text: '<img src=x onerror="alert(1)">',
          sources: [
            {
              domain: "task",
              as_of: "2026-12-05T00:00:00Z",
              status: "ok",
              source_version: "internal-secret-id",
              warning: "raw backend warning",
            },
          ],
        },
      ],
    });
    expect(container.querySelector("img")).toBeNull();
    expect(
      screen.getByText('<img src=x onerror="alert(1)">'),
    ).toBeInTheDocument();
    expect(screen.getByText(/Công việc ·/)).toBeInTheDocument();
    expect(
      screen.queryByText(/internal-secret-id|raw backend warning/),
    ).not.toBeInTheDocument();
  });
  it("renders answer visualizations when provided", () => {
    setup({
      entries: [
        {
          id: "stats",
          role: "assistant",
          text: "Tổng quan tiến độ đạt 75%.",
          result: {
            kind: "answer",
            message: "Tổng quan tiến độ đạt 75%.",
            visualizations: [
              {
                type: "kpi_grid",
                title: "Chỉ số chính",
                items: [{ label: "Hoàn thành", value: 75, unit: "%", tone: "success" }],
              },
            ],
          },
        },
      ],
    });
    expect(screen.getByLabelText("Bảng thống kê trực quan")).toBeInTheDocument();
    expect(screen.getByText("75%")).toBeInTheDocument();
  });
  it("renders assistant messages as Markdown while keeping user and error messages as plain text", () => {
    setup({
      entries: [
        {
          id: "u1",
          role: "user",
          text: "**Giữ nguyên** nội dung người dùng",
        },
        {
          id: "a1",
          role: "assistant",
          text: "### Tóm tắt\n\n- Đạt **80%** tiến độ",
        },
        {
          id: "e1",
          role: "assistant",
          error: true,
          text: "**Lỗi** kết nối",
        },
      ],
    });
    expect(
      screen.getByText("**Giữ nguyên** nội dung người dùng"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 3, name: "Tóm tắt" }),
    ).toBeInTheDocument();
    expect(screen.getByText("80%").tagName).toBe("STRONG");
    expect(screen.getByRole("alert")).toHaveTextContent("**Lỗi** kết nối");
  });
  it("disables prompt options while unavailable", () => {
    setup({ disabled: true });
    for (const button of screen.getAllByRole("button"))
      expect(button).toBeDisabled();
  });
});
