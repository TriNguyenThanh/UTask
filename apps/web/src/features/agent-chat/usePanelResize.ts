import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type RefObject,
} from "react";

import {
  readPanelSize,
  writePanelSize,
  type PanelSizePreference,
} from "./sessionStorage";

export const MIN_PANEL_WIDTH = 360;
export const DEFAULT_PANEL_WIDTH = 460;
export const EXPANDED_PANEL_WIDTH = 880;
export const EXPAND_THRESHOLD_WIDTH = 680;
export const MIN_PANEL_HEIGHT = 380;
const VIEWPORT_MARGIN = 24;
const KEY_STEP = 24;
const KEY_STEP_LARGE = 64;

export type ResizeAxis = "width" | "height" | "both";

function maxViewportWidth(): number {
  if (typeof window === "undefined") return 1200;
  return Math.max(MIN_PANEL_WIDTH, window.innerWidth - VIEWPORT_MARGIN);
}

function maxViewportHeight(): number {
  if (typeof window === "undefined") return 900;
  return Math.max(MIN_PANEL_HEIGHT, window.innerHeight - VIEWPORT_MARGIN);
}

function clampWidth(value: number): number {
  return Math.round(
    Math.min(maxViewportWidth(), Math.max(MIN_PANEL_WIDTH, value)),
  );
}

function clampHeight(value: number): number {
  return Math.round(
    Math.min(maxViewportHeight(), Math.max(MIN_PANEL_HEIGHT, value)),
  );
}

/** Quản lý kéo, phím tắt và preset mở rộng/thu gọn khung chat (anchor góc dưới-phải). */
export function usePanelResize(panelRef: RefObject<HTMLElement | null>) {
  const [customSize, setCustomSize] = useState<PanelSizePreference>(() =>
    readPanelSize(),
  );
  const [presetExpanded, setPresetExpanded] = useState(false);
  const [activeAxis, setActiveAxis] = useState<ResizeAxis | null>(null);

  const customSizeRef = useRef(customSize);
  customSizeRef.current = customSize;
  const cleanupDragRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    return () => {
      cleanupDragRef.current?.();
      cleanupDragRef.current = null;
    };
  }, []);

  const commitSize = useCallback((next: PanelSizePreference) => {
    customSizeRef.current = next;
    setCustomSize(next);
    writePanelSize(next);
  }, []);

  const isExpanded =
    customSize.width !== null
      ? customSize.width >= EXPAND_THRESHOLD_WIDTH
      : presetExpanded;
  const effectiveWidth =
    customSize.width ??
    (presetExpanded ? EXPANDED_PANEL_WIDTH : DEFAULT_PANEL_WIDTH);
  const effectiveHeight = customSize.height ?? maxViewportHeight();

  const toggleExpanded = useCallback(() => {
    const nextExpanded = !isExpanded;
    setPresetExpanded(nextExpanded);
    commitSize({ width: null, height: customSizeRef.current.height });
  }, [commitSize, isExpanded]);

  const resetAxis = useCallback(
    (axis: ResizeAxis) => {
      if (axis === "width") {
        setPresetExpanded(false);
        commitSize({ width: null, height: customSizeRef.current.height });
      } else if (axis === "height") {
        commitSize({ width: customSizeRef.current.width, height: null });
      } else {
        setPresetExpanded(false);
        commitSize({ width: null, height: null });
      }
    },
    [commitSize],
  );

  const startResize = useCallback(
    (axis: ResizeAxis, event: ReactPointerEvent<HTMLElement>) => {
      if (event.pointerType === "mouse" && event.button !== 0) return;
      event.preventDefault();
      cleanupDragRef.current?.();

      const rect = panelRef.current?.getBoundingClientRect();
      const startWidth = rect && rect.width > 0 ? rect.width : effectiveWidth;
      const startHeight =
        rect && rect.height > 0 ? rect.height : effectiveHeight;
      const startX = event.clientX;
      const startY = event.clientY;
      const maxHeightLimit = maxViewportHeight();

      setActiveAxis(axis);

      const handleMove = (moveEvent: PointerEvent) => {
        const moveX = moveEvent.clientX;
        const moveY = moveEvent.clientY;
        const nextWidth =
          (axis === "width" || axis === "both") && Number.isFinite(moveX)
            ? clampWidth(startWidth + (startX - moveX))
            : customSizeRef.current.width;
        let nextHeight = customSizeRef.current.height;
        if ((axis === "height" || axis === "both") && Number.isFinite(moveY)) {
          const rawHeight = clampHeight(startHeight + (startY - moveY));
          nextHeight = rawHeight >= maxHeightLimit ? null : rawHeight;
        }
        const next = { width: nextWidth, height: nextHeight };
        customSizeRef.current = next;
        setCustomSize(next);
      };

      const stopDrag = () => {
        cleanupDragRef.current?.();
        cleanupDragRef.current = null;
        setActiveAxis(null);
        writePanelSize(customSizeRef.current);
      };

      window.addEventListener("pointermove", handleMove);
      window.addEventListener("pointerup", stopDrag);
      window.addEventListener("pointercancel", stopDrag);
      cleanupDragRef.current = () => {
        window.removeEventListener("pointermove", handleMove);
        window.removeEventListener("pointerup", stopDrag);
        window.removeEventListener("pointercancel", stopDrag);
      };
    },
    [effectiveHeight, effectiveWidth, panelRef],
  );

  const onWidthKeyDown = useCallback(
    (event: ReactKeyboardEvent<HTMLElement>) => {
      const step = event.shiftKey ? KEY_STEP_LARGE : KEY_STEP;
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        commitSize({
          width: clampWidth(effectiveWidth + step),
          height: customSizeRef.current.height,
        });
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        commitSize({
          width: clampWidth(effectiveWidth - step),
          height: customSizeRef.current.height,
        });
      } else if (event.key === "Home") {
        event.preventDefault();
        setPresetExpanded(false);
        commitSize({ width: null, height: customSizeRef.current.height });
      } else if (event.key === "End") {
        event.preventDefault();
        setPresetExpanded(true);
        commitSize({
          width: clampWidth(
            effectiveWidth >= EXPANDED_PANEL_WIDTH
              ? maxViewportWidth()
              : EXPANDED_PANEL_WIDTH,
          ),
          height: customSizeRef.current.height,
        });
      }
    },
    [commitSize, effectiveWidth],
  );

  const onHeightKeyDown = useCallback(
    (event: ReactKeyboardEvent<HTMLElement>) => {
      const step = event.shiftKey ? KEY_STEP_LARGE : KEY_STEP;
      const maxHeightLimit = maxViewportHeight();
      if (event.key === "ArrowUp") {
        event.preventDefault();
        const next = clampHeight(effectiveHeight + step);
        commitSize({
          width: customSizeRef.current.width,
          height: next >= maxHeightLimit ? null : next,
        });
      } else if (event.key === "ArrowDown") {
        event.preventDefault();
        commitSize({
          width: customSizeRef.current.width,
          height: clampHeight(effectiveHeight - step),
        });
      } else if (event.key === "Home") {
        event.preventDefault();
        commitSize({
          width: customSizeRef.current.width,
          height: MIN_PANEL_HEIGHT,
        });
      } else if (event.key === "End") {
        event.preventDefault();
        commitSize({ width: customSizeRef.current.width, height: null });
      }
    },
    [commitSize, effectiveHeight],
  );

  const presetWidthClass = presetExpanded
    ? "w-[min(880px,calc(100vw-24px))]"
    : "w-[min(460px,calc(100vw-24px))]";
  const widthClass = customSize.width === null ? presetWidthClass : undefined;
  const heightClass =
    customSize.height === null ? "h-[calc(100dvh-24px)]" : undefined;

  const panelStyle = {
    ...(customSize.width !== null
      ? { width: `${customSize.width}px`, maxWidth: "calc(100vw - 24px)" }
      : {}),
    ...(customSize.height !== null
      ? { height: `${customSize.height}px`, maxHeight: "calc(100dvh - 24px)" }
      : {}),
  };

  return {
    activeAxis,
    isExpanded,
    effectiveWidth,
    effectiveHeight,
    maxWidth: maxViewportWidth(),
    maxHeight: maxViewportHeight(),
    widthClass,
    heightClass,
    panelStyle,
    toggleExpanded,
    resetAxis,
    startResize,
    onWidthKeyDown,
    onHeightKeyDown,
  };
}
