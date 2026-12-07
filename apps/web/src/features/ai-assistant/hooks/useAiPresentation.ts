import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type RefObject,
} from "react";

import type { AiMode, AiSurface } from "@/features/ai-assistant/types";

export const AI_MODE_STORAGE_KEY = "utask.ai.mode";
/** Từ mốc này khung gắn cạnh là một cột thật (Tailwind `2xl`); số được tính ở kế hoạch mục 3.1. */
export const AI_DOCKED_MIN_WIDTH = 1536;
/** Dưới mốc này khung chat chiếm toàn màn hình. */
export const AI_OVERLAY_MIN_WIDTH = 1024;
/**
 * Khung modal chạy hiệu ứng đóng 300ms (`SheetContent`). Quá mốc này vẫn cho điều hướng đi tiếp để
 * một khung không báo đã đóng không làm treo thao tác; đây là lưới an toàn, không phải tín hiệu chính.
 */
const CLOSE_FALLBACK_MS = 600;

type ViewportClass = "wide" | "medium" | "narrow";

function readViewport(): ViewportClass {
  const width = window.innerWidth;
  if (width >= AI_DOCKED_MIN_WIDTH) return "wide";
  return width >= AI_OVERLAY_MIN_WIDTH ? "medium" : "narrow";
}

function subscribeViewport(onChange: () => void) {
  window.addEventListener("resize", onChange);
  return () => window.removeEventListener("resize", onChange);
}

function readMode(): AiMode {
  try {
    return localStorage.getItem(AI_MODE_STORAGE_KEY) === "floating" ? "floating" : "docked";
  } catch {
    return "docked";
  }
}

function writeMode(mode: AiMode) {
  try {
    localStorage.setItem(AI_MODE_STORAGE_KEY, mode);
  } catch {
    // Storage bị chặn: chế độ chỉ giữ trong phiên.
  }
}

export function resolveSurface(mode: AiMode, viewport: ViewportClass): AiSurface {
  if (viewport === "narrow") return "fullscreen";
  if (mode === "floating") return "bubble";
  return viewport === "wide" ? "column" : "overlay";
}

/** Khung modal (Radix Dialog) bẫy focus và khóa tương tác phía sau; cột và cửa sổ nổi thì không. */
export function isModalSurface(surface: AiSurface): boolean {
  return surface === "overlay" || surface === "fullscreen";
}

export interface AiCloseOptions {
  /** Trả focus về nút mở chat. Tắt khi đóng để điều hướng, vì focus sẽ do trang đích nhận. */
  restoreFocus?: boolean;
}

export interface AiPresentation {
  mode: AiMode;
  /** Đổi chế độ; focus được giữ ở nút đổi chế độ của khung mới. */
  setMode: (mode: AiMode) => void;
  isOpen: boolean;
  /** Đã từng mở: thân chat chỉ được nạp (lazy) sau lần mở đầu và giữ nguyên để khung modal kịp chạy hiệu ứng đóng. */
  hasOpened: boolean;
  surface: AiSurface;
  isModalSurface: boolean;
  open: () => void;
  toggle: () => void;
  /**
   * Đóng khung chat. Khung modal: promise chỉ xong khi khung báo đã nhả bẫy focus
   * (`reportSurfaceClosed`) hoặc hết `CLOSE_FALLBACK_MS`. Cột và cửa sổ nổi không bẫy focus nên xong ngay.
   */
  requestClose: (options?: AiCloseOptions) => Promise<void>;
  /** Khung modal gọi khi `onCloseAutoFocus` chạy, tức bẫy focus đã nhả. */
  reportSurfaceClosed: () => void;
  launcherRef: RefObject<HTMLButtonElement>;
  /** Nút đổi chế độ của khung vừa mount gọi để biết có nhận lại focus không. */
  takeModeToggleFocus: () => boolean;
}

export function useAiPresentation(): AiPresentation {
  const [mode, setModeState] = useState<AiMode>(readMode);
  const [isOpen, setIsOpen] = useState(false);
  const [hasOpened, setHasOpened] = useState(false);
  const viewport = useSyncExternalStore(subscribeViewport, readViewport);
  const surface = resolveSurface(mode, viewport);
  const modal = isModalSurface(surface);

  const launcherRef = useRef<HTMLButtonElement>(null);
  const isOpenRef = useRef(false);
  const modalRef = useRef(modal);
  const restoreFocusRef = useRef(false);
  const modeToggleFocusRef = useRef(false);
  const closeWaitersRef = useRef(new Set<() => void>());

  useEffect(() => {
    modalRef.current = modal;
  }, [modal]);

  const open = useCallback(() => {
    isOpenRef.current = true;
    restoreFocusRef.current = false;
    setHasOpened(true);
    setIsOpen(true);
  }, []);

  const restoreLauncherFocus = useCallback(() => {
    if (!restoreFocusRef.current) return;
    restoreFocusRef.current = false;
    launcherRef.current?.focus();
  }, []);

  const requestClose = useCallback(
    (options?: AiCloseOptions) => {
      if (!isOpenRef.current) return Promise.resolve();
      isOpenRef.current = false;
      restoreFocusRef.current = options?.restoreFocus ?? true;
      const releasesFocusTrap = modalRef.current;
      setIsOpen(false);
      if (!releasesFocusTrap) return Promise.resolve();
      return new Promise<void>((resolve) => {
        const waiters = closeWaitersRef.current;
        const finish = () => {
          window.clearTimeout(timer);
          waiters.delete(finish);
          resolve();
        };
        // Lưới an toàn: khung không bao giờ báo đóng (ví dụ thân chat còn đang nạp nên Sheet chưa từng mở
        // thì không có `onCloseAutoFocus`) vẫn phải đi tiếp và trả focus, không để `restoreFocusRef` treo.
        const timer = window.setTimeout(() => {
          finish();
          restoreLauncherFocus();
        }, CLOSE_FALLBACK_MS);
        waiters.add(finish);
      });
    },
    [restoreLauncherFocus],
  );

  const toggle = useCallback(() => {
    if (isOpenRef.current) {
      void requestClose();
    } else {
      open();
    }
  }, [open, requestClose]);

  const reportSurfaceClosed = useCallback(() => {
    for (const finish of [...closeWaitersRef.current]) finish();
    restoreLauncherFocus();
  }, [restoreLauncherFocus]);

  // Cột và cửa sổ nổi không có bẫy focus nên trả focus ngay sau khi đóng; khung modal trả ở `reportSurfaceClosed`.
  useEffect(() => {
    if (isOpen || modalRef.current) return;
    restoreLauncherFocus();
  }, [isOpen, restoreLauncherFocus]);

  const setMode = useCallback((next: AiMode) => {
    writeMode(next);
    modeToggleFocusRef.current = true;
    setModeState(next);
  }, []);

  const takeModeToggleFocus = useCallback(() => {
    const wanted = modeToggleFocusRef.current;
    modeToggleFocusRef.current = false;
    return wanted;
  }, []);

  return useMemo(
    () => ({
      mode,
      setMode,
      isOpen,
      hasOpened,
      surface,
      isModalSurface: modal,
      open,
      toggle,
      requestClose,
      reportSurfaceClosed,
      launcherRef,
      takeModeToggleFocus,
    }),
    [mode, setMode, isOpen, hasOpened, surface, modal, open, toggle, requestClose, reportSurfaceClosed, takeModeToggleFocus],
  );
}

export const AiPresentationContext = createContext<AiPresentation | null>(null);

export function useAiPresentationContext(): AiPresentation {
  const value = useContext(AiPresentationContext);
  if (!value) {
    throw new Error("useAiPresentationContext must be used inside AiAssistantMount");
  }
  return value;
}
