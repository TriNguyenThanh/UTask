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
  it("prefills clarification label and value without automatically sending", async () => {
    const { props } = setup({
      entries: [
        {
          id: "one",
          role: "assistant",
          text: "Bạn muốn chọn ai?",
          result: {
            kind: "clarification",
            message: "Chọn",
            questions: [
              {
                question: "Thành viên",
                options: [{ label: "Nguyễn An", value: "member-1" }],
              },
            ],
          },
        },
      ],
    });
    await userEvent.click(screen.getByRole("button", { name: "Nguyễn An" }));
    expect(props.onPrompt).toHaveBeenCalledWith(
      'Chọn "Nguyễn An" (giá trị: member-1).',
    );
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
  it("disables prompt options while unavailable", () => {
    setup({ disabled: true });
    for (const button of screen.getAllByRole("button"))
      expect(button).toBeDisabled();
  });
});
