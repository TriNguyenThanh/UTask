import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { useState, type ReactNode } from "react";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import {
  FOCUS_BLOCKED_MESSAGE,
  FOCUS_MISSING_MESSAGE,
  useAiFocusWatcher,
} from "@/features/ai-assistant/hooks/useAiFocusWatcher";

const notify = vi.fn<(text: string) => void>();

function setup(state: unknown) {
  function wrapper({ children }: Readonly<{ children: ReactNode }>) {
    return <MemoryRouter initialEntries={[{ pathname: "/projects/p-1/info", search: "?a=1", state }]}>{children}</MemoryRouter>;
  }
  return renderHook(
    () => {
      useAiFocusWatcher(notify);
      return useLocation();
    },
    { wrapper },
  );
}

function section(id: string) {
  const element = document.createElement("section");
  element.id = id;
  element.tabIndex = -1;
  document.body.append(element);
  return element;
}

function request(focusTarget: string | undefined, extra: Record<string, unknown> = {}) {
  return { aiNavigation: { requestId: "r1", destinationId: "projectInfo", focusTarget }, ...extra };
}

/** Cho `MutationObserver` (chạy bằng microtask) và hàng đợi cập nhật của React chạy xong. */
async function flush() {
  await act(async () => {
    await Promise.resolve();
  });
}

describe("useAiFocusWatcher", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    notify.mockClear();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    document.body.replaceChildren();
  });

  it("focuses and briefly highlights the target already on the page, then removes the assistant's key from the history entry", async () => {
    const target = section("project-members");
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    const { result } = setup(request("project-members"));
    await flush();

    expect(document.activeElement).toBe(target);
    expect(scroll).toHaveBeenCalledWith({ block: "start", behavior: "smooth" });
    expect(target.dataset.aiHighlight).toBe("on");
    expect(result.current.state).toBeNull();
    expect(`${result.current.pathname}${result.current.search}`).toBe("/projects/p-1/info?a=1");
    expect(notify).not.toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(1200));
    expect(target.dataset.aiHighlight).toBeUndefined();
  });

  it("keeps the other router state keys so closing an issue panel still works", async () => {
    section("project-overview");
    const { result } = setup(request("project-overview", { issueOpenedInApp: true }));
    await flush();

    expect(result.current.state).toEqual({ issueOpenedInApp: true });
  });

  it("waits for a target that renders later", async () => {
    const { result } = setup(request("project-risk"));
    await flush();
    // Khóa của trợ lý đã được gỡ khỏi lịch sử ngay, dù việc chờ còn đang chạy.
    expect(result.current.state).toBeNull();

    const target = section("project-risk");
    await flush();

    expect(document.activeElement).toBe(target);
    expect(result.current.state).toBeNull();
  });

  it("drops the wait when the user leaves the page, and Back does not start it again", async () => {
    function wrapper({ children }: Readonly<{ children: ReactNode }>) {
      return (
        <MemoryRouter initialEntries={[{ pathname: "/projects/p-1/info", state: request("project-members") }]}>{children}</MemoryRouter>
      );
    }
    const { result } = renderHook(
      () => {
        useAiFocusWatcher(notify);
        return { location: useLocation(), navigate: useNavigate() };
      },
      { wrapper },
    );
    await flush();
    expect(result.current.location.state).toBeNull();

    await act(async () => {
      await result.current.navigate("/my-work");
    });
    await act(async () => {
      await result.current.navigate(-1);
    });
    const target = section("project-members");
    await flush();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });

    expect(document.activeElement).not.toBe(target);
    expect(notify).not.toHaveBeenCalled();
  });

  it("tells the user when the target never appears instead of reporting success", async () => {
    const { result } = setup(request("project-risk"));
    await flush();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });

    expect(notify).toHaveBeenCalledTimes(1);
    expect(notify).toHaveBeenCalledWith(FOCUS_MISSING_MESSAGE);
    expect(result.current.state).toBeNull();
  });

  it("does not scroll, highlight or focus while another dialog is open or still closing, and goes on once it is gone", async () => {
    const target = section("project-members");
    const dialog = document.createElement("div");
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("data-state", "open");
    document.body.append(dialog);
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");

    setup(request("project-members"));
    await flush();
    expect(document.activeElement).not.toBe(target);
    expect(target.dataset.aiHighlight).toBeUndefined();
    expect(scroll).not.toHaveBeenCalled();

    // Hộp thoại đã đóng nhưng còn nằm trong trang (đang chạy hiệu ứng đóng) vẫn chưa được phép giành lại màn hình.
    dialog.setAttribute("data-state", "closed");
    document.body.append(document.createElement("div")); // một thay đổi bất kỳ của trang buộc watcher thử lại
    await flush();
    expect(document.activeElement).not.toBe(target);
    expect(scroll).not.toHaveBeenCalled();

    dialog.remove();
    await flush();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(document.activeElement).toBe(target);
    expect(notify).not.toHaveBeenCalled();
  });

  it("keeps the focus on the target when a real dialog hands focus back to the button that opened it", async () => {
    function Watcher() {
      useAiFocusWatcher(notify);
      return null;
    }
    function Harness({ watching }: Readonly<{ watching: boolean }>) {
      const [open, setOpen] = useState(true);
      return (
        <>
          <section id="project-members" tabIndex={-1} />
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
              <button type="button">Mở hộp thoại</button>
            </DialogTrigger>
            <DialogContent>
              <DialogTitle>Hộp thoại khác</DialogTitle>
              <DialogDescription>Hộp thoại do người dùng tự mở.</DialogDescription>
              <button type="button" onClick={() => setOpen(false)}>
                Đóng hộp thoại
              </button>
            </DialogContent>
          </Dialog>
          {watching ? <Watcher /> : null}
        </>
      );
    }
    const tree = (watching: boolean) => (
      <MemoryRouter initialEntries={[{ pathname: "/projects/p-1/info", state: request("project-members") }]}>
        <Harness watching={watching} />
      </MemoryRouter>
    );
    // Hộp thoại phải đã mở trước khi trợ lý bắt đầu chờ, như khi người dùng tự mở nó giữa chừng.
    const { rerender } = render(tree(false));
    await flush();
    rerender(tree(true));
    await flush();
    const target = document.getElementById("project-members");
    expect(document.activeElement).not.toBe(target);

    fireEvent.click(screen.getByRole("button", { name: "Đóng hộp thoại" }));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(document.activeElement).toBe(target);
    expect(document.activeElement).not.toBe(screen.getByRole("button", { name: "Mở hộp thoại" }));
  });

  it("gives up with an explanation when a dialog stays open until the deadline", async () => {
    const target = section("project-members");
    const dialog = document.createElement("div");
    dialog.setAttribute("role", "alertdialog");
    dialog.setAttribute("data-state", "open");
    document.body.append(dialog);

    setup(request("project-members"));
    await flush();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });

    expect(notify).toHaveBeenCalledWith(FOCUS_BLOCKED_MESSAGE);
    expect(document.activeElement).not.toBe(target);
    expect(target.dataset.aiHighlight).toBeUndefined();
  });

  it("ignores targets outside the allowlist and still cleans the state", async () => {
    const outsider = section("danger-zone");
    const { result } = setup(request("danger-zone"));
    await flush();

    expect(document.activeElement).not.toBe(outsider);
    expect(notify).not.toHaveBeenCalled();
    expect(result.current.state).toBeNull();
  });

  it("ignores router state that did not come from the assistant", async () => {
    const { result } = setup({ issueOpenedInApp: true });
    await flush();

    expect(result.current.state).toEqual({ issueOpenedInApp: true });
  });

  it("scrolls without animation for people who asked for reduced motion", async () => {
    section("project-members");
    vi.spyOn(window, "matchMedia").mockReturnValue({ matches: true } as MediaQueryList);
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    setup(request("project-members"));
    await flush();

    expect(scroll).toHaveBeenCalledWith({ block: "start", behavior: "auto" });
  });

  it("does nothing for an ordinary navigation", async () => {
    const { result } = setup(null);
    await flush();

    expect(result.current.state).toBeNull();
    expect(notify).not.toHaveBeenCalled();
  });
});
