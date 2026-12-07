import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";

import { useAiPresentation } from "@/features/ai-assistant/hooks/useAiPresentation";

function setViewportWidth(width: number) {
  Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: width });
}

function attachLauncher(result: { current: ReturnType<typeof useAiPresentation> }) {
  const launcher = document.createElement("button");
  document.body.append(launcher);
  Object.assign(result.current.launcherRef, { current: launcher });
  return launcher;
}

let setTimeoutSpy: MockInstance<typeof window.setTimeout>;
let clearTimeoutSpy: MockInstance<typeof window.clearTimeout>;

// Mốc 600 ms là lưới an toàn của `requestClose`; bộ lập lịch của React cũng dùng `setTimeout` nên không đếm cả bộ hẹn giờ.
function safetyNetTimers() {
  return setTimeoutSpy.mock.calls.flatMap((call, index) => (call[1] === 600 ? [setTimeoutSpy.mock.results[index]?.value] : []));
}

describe("useAiPresentation requestClose", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    setTimeoutSpy = vi.spyOn(window, "setTimeout");
    clearTimeoutSpy = vi.spyOn(window, "clearTimeout");
  });
  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
    setViewportWidth(1024);
    document.body.replaceChildren();
  });

  it("modal surface: resolves on the surface's own report, long before the safety net, and leaves no timer behind", async () => {
    setViewportWidth(1280);
    const { result } = renderHook(() => useAiPresentation());
    expect(result.current.isModalSurface).toBe(true);
    const launcher = attachLauncher(result);
    act(() => result.current.open());

    let settled = false;
    let closed!: Promise<void>;
    act(() => {
      closed = result.current.requestClose();
      void closed.then(() => {
        settled = true;
      });
    });
    const [safetyNet] = safetyNetTimers();
    expect(safetyNetTimers()).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(599);
    expect(settled).toBe(false);

    act(() => result.current.reportSurfaceClosed());
    await closed;

    expect(settled).toBe(true);
    expect(clearTimeoutSpy).toHaveBeenCalledWith(safetyNet);
    expect(launcher).toHaveFocus();
  });

  it("modal surface that never reports (Sheet not mounted yet): the safety net still resolves and restores focus", async () => {
    setViewportWidth(1280);
    const { result } = renderHook(() => useAiPresentation());
    const launcher = attachLauncher(result);
    act(() => result.current.open());

    let closed!: Promise<void>;
    act(() => {
      closed = result.current.requestClose();
    });
    await vi.advanceTimersByTimeAsync(600);
    await closed;

    expect(launcher).toHaveFocus();
    // Không còn cờ trả focus treo: lần đóng sau không bị kéo focus về nút mở.
    launcher.blur();
    act(() => result.current.open());
    act(() => {
      void result.current.requestClose({ restoreFocus: false });
    });
    act(() => result.current.reportSurfaceClosed());
    expect(launcher).not.toHaveFocus();
  });

  it("closing for navigation never takes focus back to the launcher", async () => {
    setViewportWidth(1280);
    const { result } = renderHook(() => useAiPresentation());
    const launcher = attachLauncher(result);
    act(() => result.current.open());

    let closed!: Promise<void>;
    act(() => {
      closed = result.current.requestClose({ restoreFocus: false });
    });
    act(() => result.current.reportSurfaceClosed());
    await closed;

    expect(launcher).not.toHaveFocus();
  });

  it("non-modal surface has no focus trap to wait for: resolves at once without arming a timer", async () => {
    setViewportWidth(1600);
    const { result } = renderHook(() => useAiPresentation());
    expect(result.current.isModalSurface).toBe(false);
    const launcher = attachLauncher(result);
    act(() => result.current.open());

    let closed!: Promise<void>;
    act(() => {
      closed = result.current.requestClose();
    });
    await closed;

    expect(safetyNetTimers()).toHaveLength(0);
    expect(result.current.isOpen).toBe(false);
    expect(launcher).toHaveFocus();
  });

  it("closing a chat that is already closed resolves without side effects", async () => {
    const { result } = renderHook(() => useAiPresentation());
    await expect(result.current.requestClose()).resolves.toBeUndefined();
    expect(vi.getTimerCount()).toBe(0);
  });
});
