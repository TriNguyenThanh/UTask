import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { FOCUS_TARGET_ELEMENT_IDS, isFocusTargetId } from "@/features/ai-assistant/navigation/focusTargets";
import type { FocusTargetId } from "@/features/ai-assistant/navigation/destinations";

export const FOCUS_MISSING_MESSAGE = "Đã mở trang nhưng chưa tìm thấy phần bạn cần.";
export const FOCUS_BLOCKED_MESSAGE =
  "Đã mở trang, nhưng bạn đang mở một hộp thoại khác nên mình chưa đưa bạn tới đúng phần.";

const WAIT_LIMIT_MS = 5000;
const HIGHLIGHT_MS = 1200;
// Tính cả hộp thoại đã đóng nhưng chưa gỡ khỏi trang (đang chạy hiệu ứng đóng): Radix trả focus về nút mở hộp thoại sau khi gỡ.
const BLOCKING_DIALOG = '[role="dialog"][data-state], [role="alertdialog"][data-state]';

interface AiNavigationRequest {
  requestId: string;
  focusTarget: FocusTargetId | null;
}

/** Đọc `location.state.aiNavigation`, bỏ qua mọi giá trị không đúng dạng (state có thể do trang khác đặt). */
function readRequest(state: unknown): AiNavigationRequest | null {
  if (typeof state !== "object" || state === null || !("aiNavigation" in state)) return null;
  const request = state.aiNavigation;
  if (typeof request !== "object" || request === null || !("requestId" in request) || typeof request.requestId !== "string") return null;
  const target = "focusTarget" in request ? request.focusTarget : undefined;
  return { requestId: request.requestId, focusTarget: isFocusTargetId(target) ? target : null };
}

/** Giữ nguyên mọi khóa khác của router state (ví dụ `issueOpenedInApp`), chỉ bỏ khóa của trợ lý. */
function withoutAiNavigation(state: unknown): Record<string, unknown> | null {
  if (typeof state !== "object" || state === null) return null;
  const rest = Object.fromEntries(Object.entries(state).filter(([key]) => key !== "aiNavigation"));
  return Object.keys(rest).length > 0 ? rest : null;
}

function prefersReducedMotion(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

type FocusAttempt = "missing" | "blocked" | "settling";

/** Chỉ một khu vực được làm nổi tại một thời điểm; lần làm nổi mới hủy hẹn giờ gỡ của lần trước. */
let highlightTimer: number | undefined;

/** Cuộn, focus và làm nổi khu vực đích (ba bước này đổi màn hình, nên chỉ chạy khi không còn hộp thoại nào). */
function revealTarget(element: HTMLElement): void {
  element.scrollIntoView({ block: "start", behavior: prefersReducedMotion() ? "auto" : "smooth" });
  element.focus({ preventScroll: true });
  window.clearTimeout(highlightTimer);
  element.dataset.aiHighlight = "on";
  highlightTimer = window.setTimeout(() => {
    delete element.dataset.aiHighlight;
  }, HIGHLIGHT_MS);
}

/**
 * Chạy sau khi route đổi: nếu lần điều hướng do trợ lý phát (`location.state.aiNavigation`) kèm khu vực focus trong danh sách
 * cho phép, chờ phần tử xuất hiện (tối đa 5 giây), cuộn, focus rồi làm nổi. Không đóng/mở khung chat; việc đó thuộc `go()`.
 *
 * Khóa `aiNavigation` được gỡ khỏi mục lịch sử NGAY khi nhận yêu cầu, không đợi chờ xong: người dùng rời trang giữa chừng
 * thì Back hay tải lại cũng không chạy lại việc focus. Yêu cầu đang chờ nằm trong `pending` (ref) nên việc gỡ khóa, và việc
 * effect chạy lại do `StrictMode` hay do đổi `location`, không làm mất nó; nó chỉ bị bỏ khi người dùng sang trang khác.
 */
export function useAiFocusWatcher(notify: (text: string) => void): void {
  const location = useLocation();
  const navigate = useNavigate();
  const handled = useRef<string | null>(null);
  const pending = useRef<{ focusTarget: FocusTargetId; pathname: string } | null>(null);

  useEffect(() => {
    const request = readRequest(location.state);
    if (request && handled.current !== request.requestId) {
      handled.current = request.requestId;
      pending.current = request.focusTarget ? { focusTarget: request.focusTarget, pathname: location.pathname } : null;
      void navigate(`${location.pathname}${location.search}${location.hash}`, {
        replace: true,
        preventScrollReset: true,
        state: withoutAiNavigation(location.state),
      });
    } else if (pending.current && pending.current.pathname !== location.pathname) {
      pending.current = null;
    }

    const waiting = pending.current;
    if (!waiting) return;
    const { focusTarget } = waiting;

    let lastAttempt: FocusAttempt = "missing";
    let settleTimer: number | undefined;
    let finished = false;
    const finish = (message: string | null) => {
      if (finished) return;
      finished = true;
      pending.current = null;
      observer.disconnect();
      window.clearTimeout(deadline);
      window.clearTimeout(settleTimer);
      if (message) notify(message);
    };
    const attempt = () => {
      if (settleTimer !== undefined) return;
      const element = document.getElementById(FOCUS_TARGET_ELEMENT_IDS[focusTarget]);
      if (!element) {
        lastAttempt = "missing";
        return;
      }
      if (document.querySelector(BLOCKING_DIALOG)) {
        lastAttempt = "blocked";
        return;
      }
      if (lastAttempt === "blocked") {
        // Radix trả focus về nút đã mở hộp thoại bằng `setTimeout(0)` ngay sau khi gỡ hộp thoại: chờ một lượt để việc đó chạy
        // trước, nếu không focus vừa đặt cho khu vực đích sẽ bị giành lại.
        lastAttempt = "settling";
        settleTimer = window.setTimeout(() => {
          settleTimer = undefined;
          attempt();
        }, 0);
        return;
      }
      revealTarget(element);
      finish(null);
    };

    const observer = new MutationObserver(attempt);
    const deadline = window.setTimeout(() => {
      finish(lastAttempt === "missing" ? FOCUS_MISSING_MESSAGE : FOCUS_BLOCKED_MESSAGE);
    }, WAIT_LIMIT_MS);
    observer.observe(document.body, { childList: true, subtree: true });
    attempt();

    return () => {
      finished = true;
      observer.disconnect();
      window.clearTimeout(deadline);
      window.clearTimeout(settleTimer);
    };
  }, [location, navigate, notify]);
}
