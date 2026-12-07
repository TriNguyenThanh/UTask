import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { axeViolations } from "@/test/axe";
import { leaderTestSession, renderAppRoutes } from "@/test/render";
import { setViewportWidth } from "@/test/viewport";

const OPEN_NAME = "Mở trợ lý UTask";
const PANEL_NAME = "Trợ lý UTask";
const COMPOSER_NAME = "Nội dung câu hỏi";
const SPRINT = /Sprint là một chu kỳ làm việc/;
const BACKLOG = /Backlog là danh sách các công việc/;
/** Chỉ tìm trong bong bóng tin nhắn: vùng thông báo ẩn cũng đọc lại nguyên câu trả lời. */
const BUBBLE = { selector: "p" } as const;

async function openAssistant(width = 1600, route = "/my-work") {
  setViewportWidth(width);
  const view = renderAppRoutes(route, leaderTestSession);
  await screen.findByRole("navigation", { name: "Điều hướng chính" });
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: OPEN_NAME }));
  const panel = await screen.findByRole("complementary", { name: PANEL_NAME });
  return { ...view, user, panel };
}

function composer() {
  return screen.getByRole("textbox", { name: COMPOSER_NAME });
}

/** Giả lập hình học vùng cuộn: jsdom không có bố cục nên `scrollHeight`/`clientHeight` luôn bằng 0. */
function stubScrollGeometry(region: HTMLElement, { scrollHeight = 1000, clientHeight = 400 } = {}) {
  let scrollTop = 0;
  Object.defineProperty(region, "scrollHeight", { configurable: true, value: scrollHeight });
  Object.defineProperty(region, "clientHeight", { configurable: true, value: clientHeight });
  Object.defineProperty(region, "scrollTop", {
    configurable: true,
    get: () => scrollTop,
    set: (value: number) => {
      scrollTop = value;
    },
  });
  return {
    scrollTo(value: number) {
      scrollTop = value;
      fireEvent.scroll(region);
    },
    get scrollTop() {
      return scrollTop;
    },
  };
}

describe("AI assistant conversation", () => {
  beforeEach(() => {
    localStorage.clear();
    // Độ trễ thấp nhất (200 ms) để các lượt hỏi đáp trong test ngắn và ổn định.
    vi.spyOn(Math, "random").mockReturnValue(0);
  });
  afterEach(() => {
    vi.restoreAllMocks();
    setViewportWidth(1024);
  });

  it("holds a multi-turn conversation and announces each answer as a full sentence", async () => {
    const { user, panel } = await openAssistant();
    expect(within(panel).getByText("Chưa có tin nhắn nào")).toBeInTheDocument();

    await user.type(composer(), "Sprint là gì?{Enter}");
    expect(within(panel).getByRole("status")).toHaveTextContent("Trợ lý đang soạn câu trả lời.");
    expect(await within(panel).findByText(SPRINT, BUBBLE)).toBeInTheDocument();
    expect(within(panel).getByRole("status")).toHaveTextContent(/^Trợ lý: Sprint là một chu kỳ/);

    await user.type(composer(), "Backlog dùng để làm gì?{Enter}");
    expect(await within(panel).findByText(BACKLOG, BUBBLE)).toBeInTheDocument();

    // Cả hai lượt vẫn nằm trong lịch sử, theo đúng thứ tự.
    const region = within(panel).getByRole("region", { name: "Nội dung hội thoại" });
    expect(region.textContent).toMatch(/Sprint là gì\?.*Sprint là một chu kỳ.*Backlog dùng để làm gì\?.*Backlog là danh sách/s);
    expect(composer()).toHaveValue("");
  });

  it("never sends an empty question or a second one while the assistant is replying", async () => {
    const { user, panel } = await openAssistant();
    const send = within(panel).getByRole("button", { name: "Gửi câu hỏi" });
    expect(send).toBeDisabled();
    await user.type(composer(), "   {Enter}");
    expect(within(panel).getByText("Chưa có tin nhắn nào")).toBeInTheDocument();
    await user.clear(composer());

    await user.type(composer(), "Sprint là gì?{Enter}");
    // Đặt cả câu một lần: gõ từng phím mất thời gian thật và có thể kéo dài qua lúc trợ lý trả lời xong.
    fireEvent.change(composer(), { target: { value: "Câu thứ hai" } });
    fireEvent.keyDown(composer(), { key: "Enter" });

    // Câu thứ hai chưa được gửi và vẫn nằm trong ô nhập để gửi sau.
    expect(within(panel).queryByText("Câu thứ hai", BUBBLE)).not.toBeInTheDocument();
    expect(composer()).toHaveValue("Câu thứ hai");
    expect(send).toBeDisabled();

    await within(panel).findByText(SPRINT, BUBBLE);
    expect(send).toBeEnabled();
  });

  it("Shift+Enter starts a new line and Enter sends", async () => {
    const { user, panel } = await openAssistant();

    await user.type(composer(), "dòng một{Shift>}{Enter}{/Shift}dòng hai");
    expect(composer()).toHaveValue("dòng một\ndòng hai");
    expect(within(panel).queryByRole("status")).toHaveTextContent("");

    await user.keyboard("{Enter}");
    expect(await within(panel).findByText("dòng một", { exact: false, selector: "p" })).toBeInTheDocument();
    expect(composer()).toHaveValue("");
  });

  it("does not send while an input method is still composing a Vietnamese syllable", async () => {
    const { panel } = await openAssistant();
    fireEvent.change(composer(), { target: { value: "xin chào" } });

    fireEvent.keyDown(composer(), { key: "Enter", isComposing: true });
    expect(composer()).toHaveValue("xin chào");
    expect(within(panel).getByRole("button", { name: "Gửi câu hỏi" })).toBeEnabled();

    fireEvent.keyDown(composer(), { key: "Enter" });
    await waitFor(() => expect(composer()).toHaveValue(""));
  });

  it("shows a retry button after a failure and answers on retry without repeating the question", async () => {
    const { user, panel } = await openAssistant();

    await user.type(composer(), "thử lỗi{Enter}");
    const retry = await within(panel).findByRole("button", { name: "Thử lại" });
    expect(within(panel).getByRole("status")).toHaveTextContent("Trợ lý chưa trả lời được câu này. Bạn có thể bấm Thử lại.");

    await user.click(retry);
    expect(await within(panel).findByText(/Mình chưa hiểu rõ ý bạn/, BUBBLE)).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Thử lại" })).not.toBeInTheDocument();
    expect(within(panel).getAllByText("thử lỗi", { selector: "p" })).toHaveLength(1);
  });

  it("follows new messages only while the reader is near the bottom, otherwise offers a jump button", async () => {
    const { user, panel } = await openAssistant();
    const region = within(panel).getByRole("region", { name: "Nội dung hội thoại" });
    const scroll = stubScrollGeometry(region);

    // Đang ở cách đáy đúng 80px (1000 - 520 - 400): vẫn coi là gần đáy.
    scroll.scrollTo(520);
    await user.type(composer(), "Sprint là gì?{Enter}");
    await within(panel).findByText(SPRINT, BUBBLE);
    expect(scroll.scrollTop).toBe(1000);
    expect(within(panel).queryByRole("button", { name: "Có tin nhắn mới" })).not.toBeInTheDocument();

    // Người dùng cuộn lên đọc tin cũ trong lúc trợ lý đang soạn: tin mới không được kéo họ xuống.
    await user.type(composer(), "Backlog dùng để làm gì?{Enter}");
    scroll.scrollTo(100);
    await within(panel).findByText(BACKLOG, BUBBLE);
    expect(scroll.scrollTop).toBe(100);
    const jump = within(panel).getByRole("button", { name: "Có tin nhắn mới" });

    await user.click(jump);
    expect(scroll.scrollTop).toBe(1000);
    expect(within(panel).queryByRole("button", { name: "Có tin nhắn mới" })).not.toBeInTheDocument();
  });

  it("creates, switches and deletes conversations from the menu", async () => {
    const { user, panel } = await openAssistant();
    await user.type(composer(), "Sprint là gì?{Enter}");
    await within(panel).findByText(SPRINT, BUBBLE);

    await user.click(within(panel).getByRole("button", { name: "Các hội thoại" }));
    await user.click(await screen.findByRole("menuitem", { name: "Hội thoại mới" }));
    expect(within(panel).getByText("Chưa có tin nhắn nào")).toBeInTheDocument();
    expect(within(panel).queryByText(SPRINT, BUBBLE)).not.toBeInTheDocument();

    await user.click(within(panel).getByRole("button", { name: "Các hội thoại" }));
    await user.click(await screen.findByRole("menuitemradio", { name: "Sprint là gì?" }));
    expect(within(panel).getByText(SPRINT, BUBBLE)).toBeInTheDocument();

    await user.click(within(panel).getByRole("button", { name: "Các hội thoại" }));
    await user.click(await screen.findByRole("menuitem", { name: "Xóa hội thoại đang mở" }));
    expect(within(panel).queryByText(SPRINT, BUBBLE)).not.toBeInTheDocument();
    // Còn lại hội thoại trống đã tạo trước đó.
    expect(within(panel).getByText("Chưa có tin nhắn nào")).toBeInTheDocument();
  });

  it("keeps messages and the unsent draft when the display mode changes, the chat is closed, or the page changes", async () => {
    const { user, panel, router } = await openAssistant();
    await user.type(composer(), "Sprint là gì?{Enter}");
    await within(panel).findByText(SPRINT, BUBBLE);
    await user.type(composer(), "câu dang dở");

    // Đổi sang cửa sổ nổi: khung chat được dựng lại nhưng hội thoại và bản nháp vẫn còn.
    await user.click(within(panel).getByRole("button", { name: "Chuyển trợ lý thành cửa sổ nổi" }));
    const floating = await screen.findByRole("region", { name: PANEL_NAME });
    expect(within(floating).getByText(SPRINT, BUBBLE)).toBeInTheDocument();
    expect(composer()).toHaveValue("câu dang dở");

    // Đóng rồi mở lại.
    await user.click(within(floating).getByRole("button", { name: "Đóng trợ lý" }));
    await user.click(await screen.findByRole("button", { name: OPEN_NAME }));
    expect(within(await screen.findByRole("region", { name: PANEL_NAME })).getByText(SPRINT, BUBBLE)).toBeInTheDocument();

    // Đổi trang.
    await act(async () => {
      await router.navigate("/projects");
    });
    expect(within(screen.getByRole("region", { name: PANEL_NAME })).getByText(SPRINT, BUBBLE)).toBeInTheDocument();
    expect(composer()).toHaveValue("câu dang dở");
  });

  it("shows which page the assistant thinks the user is on and updates it when the page changes", async () => {
    const { panel, router } = await openAssistant();
    expect(within(panel).getByText("Bàn làm việc")).toBeInTheDocument();

    await act(async () => {
      await router.navigate("/projects");
    });
    expect(await within(panel).findByText("Danh sách dự án")).toBeInTheDocument();
  });

  it("has no accessibility violations while the conversation, composer and menu are on screen", async () => {
    const { user, panel } = await openAssistant();
    await user.type(composer(), "Sprint là gì?{Enter}");
    await within(panel).findByText(SPRINT, BUBBLE);
    expect(await axeViolations(panel)).toEqual([]);

    await user.click(within(panel).getByRole("button", { name: "Các hội thoại" }));
    const menu = await screen.findByRole("menu");
    expect(await axeViolations(menu)).toEqual([]);
  });

  it("closes only the conversation menu when Escape is pressed inside it, not the whole panel", async () => {
    const { user, panel } = await openAssistant();
    await user.click(within(panel).getByRole("button", { name: "Các hội thoại" }));
    await screen.findByRole("menuitem", { name: "Hội thoại mới" });

    await user.keyboard("{Escape}");

    await waitFor(() => expect(screen.queryByRole("menuitem", { name: "Hội thoại mới" })).not.toBeInTheDocument());
    expect(screen.getByRole("complementary", { name: PANEL_NAME })).toBeInTheDocument();
  });

  it("writes no conversation text to browser storage", async () => {
    const { user, panel } = await openAssistant();
    await user.type(composer(), "Sprint là gì?{Enter}");
    await within(panel).findByText(SPRINT, BUBBLE);
    await user.type(composer(), "câu dang dở");

    const stored = [localStorage, sessionStorage].flatMap((storage) =>
      Object.keys(storage).map((key) => `${key}=${storage.getItem(key)}`),
    );
    expect(stored.join("\n")).not.toMatch(/Sprint|dang dở/);
  });
});
