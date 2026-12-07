import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { leaderTestSession, renderAppRoutes } from "@/test/render";

const MODE_KEY = "utask.ai.mode";
const OPEN_NAME = "Mở trợ lý UTask";
const PANEL_NAME = "Trợ lý UTask";

function setViewportWidth(width: number) {
  Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: width });
}

async function renderAtWidth(width: number, route = "/my-work") {
  setViewportWidth(width);
  const view = renderAppRoutes(route, leaderTestSession);
  await screen.findByRole("navigation", { name: "Điều hướng chính" });
  return view;
}

describe("AI assistant presentation", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => setViewportWidth(1024));

  it("opens as a modal overlay between 1024px and 1535px and returns focus to the launcher on close", async () => {
    await renderAtWidth(1280);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    expect(await screen.findByRole("dialog", { name: PANEL_NAME })).toHaveAttribute("data-ai-surface", "overlay");

    await user.click(screen.getByRole("button", { name: "Đóng trợ lý" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole("button", { name: OPEN_NAME })).toHaveFocus());
  });

  it("is a column beside the page from 1536px: pushes the content, never traps focus or hides the sidebar", async () => {
    await renderAtWidth(1600);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    const column = await screen.findByRole("complementary", { name: PANEL_NAME });

    expect(column).toHaveAttribute("data-ai-surface", "column");
    expect(column.parentElement).toHaveClass("lg:grid-cols-[var(--sidebar-width)_minmax(0,1fr)_25rem]");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    // Một khung modal sẽ đánh dấu aria-hidden phần còn lại của trang; cột thì không.
    expect(screen.getByRole("navigation", { name: "Điều hướng chính" })).toBeVisible();
    expect(screen.getByRole("main")).toBeVisible();
  });

  it("floating mode is a non-modal window and leaves the page usable", async () => {
    localStorage.setItem(MODE_KEY, "floating");
    await renderAtWidth(1280);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    expect(await screen.findByRole("region", { name: PANEL_NAME })).toHaveAttribute("data-ai-surface", "bubble");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Điều hướng chính" })).toBeVisible();
  });

  it("fills the screen below 1024px in either mode and offers no mode switch there", async () => {
    localStorage.setItem(MODE_KEY, "floating");
    await renderAtWidth(800);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    const dialog = await screen.findByRole("dialog", { name: PANEL_NAME });

    expect(dialog).toHaveAttribute("data-ai-surface", "fullscreen");
    expect(screen.queryByRole("button", { name: /Gắn trợ lý|cửa sổ nổi/ })).not.toBeInTheDocument();
  });

  it("stores only the mode: switching keeps focus on the toggle, a reload starts closed in the chosen mode", async () => {
    const first = await renderAtWidth(1600);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    await user.click(await screen.findByRole("button", { name: "Chuyển trợ lý thành cửa sổ nổi" }));

    expect(await screen.findByRole("region", { name: PANEL_NAME })).toBeInTheDocument();
    expect(localStorage.getItem(MODE_KEY)).toBe("floating");
    await waitFor(() => expect(screen.getByRole("button", { name: "Gắn trợ lý vào cạnh phải" })).toHaveFocus());
    expect(Object.keys(localStorage)).toEqual([MODE_KEY]);

    first.unmount();
    await renderAtWidth(1600);
    expect(screen.queryByRole("region", { name: PANEL_NAME })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    expect(await screen.findByRole("region", { name: PANEL_NAME })).toBeInTheDocument();
  });

  it("stays open and mounted when the route changes", async () => {
    const { router } = await renderAtWidth(1600);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    const column = await screen.findByRole("complementary", { name: PANEL_NAME });

    await act(() => router.navigate("/projects"));
    await waitFor(() => expect(router.state.location.pathname).toBe("/projects"));

    expect(screen.getByRole("complementary", { name: PANEL_NAME })).toBe(column);
  });

  it("Escape closes a non-modal window from inside it, and Alt+Shift+A toggles it", async () => {
    await renderAtWidth(1600);
    const user = userEvent.setup();

    fireEvent.keyDown(window, { key: "A", code: "KeyA", altKey: true, shiftKey: true });
    expect(await screen.findByRole("complementary", { name: PANEL_NAME })).toBeInTheDocument();

    screen.getByRole("button", { name: "Đóng trợ lý" }).focus();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("complementary", { name: PANEL_NAME })).not.toBeInTheDocument());
    expect(screen.getByRole("button", { name: OPEN_NAME })).toHaveFocus();

    fireEvent.keyDown(window, { key: "A", code: "KeyA", altKey: true, shiftKey: true });
    expect(await screen.findByRole("complementary", { name: PANEL_NAME })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "A", code: "KeyA", altKey: true, shiftKey: true });
    await waitFor(() => expect(screen.queryByRole("complementary", { name: PANEL_NAME })).not.toBeInTheDocument());
  });

  it("moves focus into a non-modal panel when it opens, so keyboard users do not land on the page body", async () => {
    await renderAtWidth(1600);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: OPEN_NAME }));

    const column = await screen.findByRole("complementary", { name: PANEL_NAME });
    await waitFor(() => expect(column).toContainElement(document.activeElement as HTMLElement));
    expect(screen.queryByRole("button", { name: OPEN_NAME })).not.toBeInTheDocument();
  });

  it("keeps the assistant usable when the window is resized while it is open", async () => {
    await renderAtWidth(1280);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: OPEN_NAME }));
    expect(await screen.findByRole("dialog", { name: PANEL_NAME })).toBeInTheDocument();

    // Cửa sổ rộng ra: lớp phủ modal trở thành cột, focus phải vào cột chứ không rơi về body.
    setViewportWidth(1600);
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });
    const column = await screen.findByRole("complementary", { name: PANEL_NAME });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await waitFor(() => expect(column).toContainElement(document.activeElement as HTMLElement));

    // Cửa sổ hẹp lại dưới 1024px: cột trở thành toàn màn hình, vẫn còn mở.
    setViewportWidth(800);
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });
    expect(await screen.findByRole("dialog", { name: PANEL_NAME })).toHaveAttribute("data-ai-surface", "fullscreen");
  });
});
