import { useCallback, useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { useAiPageContext, type AiPageContext } from "@/features/ai-assistant/context/pageContext";
import type { AiPresentation } from "@/features/ai-assistant/hooks/useAiPresentation";
import { buildAiNavigationState } from "@/features/ai-assistant/navigation/navigationState";
import { resolveDestination, type ReadyResolution, type Resolution } from "@/features/ai-assistant/navigation/resolver";
import { createResolverEnv } from "@/features/ai-assistant/navigation/resolverEnv";
import type { NavigationIntent } from "@/features/ai-assistant/types";
import { useAuth } from "@/features/auth/AuthProvider";

export interface AiNavigation {
  /** Giải một ý định với `context` cho trước (mặc định: trang hiện tại). Đọc kho danh sách và cờ dịch vụ tại lúc gọi. */
  resolve: (intent: NavigationIntent, context?: AiPageContext) => Resolution;
  /**
   * Điều hướng tới một đích đã `ready`. Khung chat dạng modal (lớp phủ, toàn màn hình) được đóng TRƯỚC, vì bẫy focus của nó
   * sẽ giữ focus và làm trang đích không nhận được focus; cột và cửa sổ nổi không bẫy focus nên chat vẫn mở.
   */
  go: (target: ReadyResolution) => Promise<void>;
  /** Khung chat có đang mở tại lúc gọi (đọc qua ref, không bị đóng băng theo lần render). */
  isOpen: () => boolean;
}

export function useAiNavigation(presentation: AiPresentation): AiNavigation {
  const navigate = useNavigate();
  const location = useLocation();
  const { user } = useAuth();
  const context = useAiPageContext();
  const live = useRef({ presentation, navigate, location, user, context });

  useEffect(() => {
    live.current = { presentation, navigate, location, user, context };
  });

  const resolve = useCallback((intent: NavigationIntent, snapshot?: AiPageContext) => {
    const { user: currentUser, context: currentContext } = live.current;
    return resolveDestination(intent, createResolverEnv(currentUser, snapshot ?? currentContext));
  }, []);

  const go = useCallback(async (target: ReadyResolution) => {
    const requestId = crypto.randomUUID();
    if (live.current.presentation.isModalSurface) {
      await live.current.presentation.requestClose({ restoreFocus: false });
    }
    // Đọc lại sau khi chờ: trang có thể đã đổi trong lúc khung chat chạy hiệu ứng đóng.
    const { navigate: navigateTo, location: current } = live.current;
    const { state, replace } = buildAiNavigationState(
      { requestId, destinationId: target.destinationId, focusTarget: target.focusTarget },
      target.path,
      current,
    );
    void navigateTo(target.path, { state, replace });
  }, []);

  const isOpen = useCallback(() => live.current.presentation.isOpen, []);

  return { resolve, go, isOpen };
}
