import { useQueryClient } from "@tanstack/react-query";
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
  go: (target: ReadyResolution, options?: { retried?: boolean }) => Promise<void>;
  /** Khung chat có đang mở tại lúc gọi (đọc qua ref, không bị đóng băng theo lần render). */
  isOpen: () => boolean;
  /**
   * Trang `pathname` vừa báo lỗi tải: nếu đó là đích của lần điều hướng gần nhất do trợ lý phát (trong 15 giây) thì trả ý định
   * đó và bỏ nhớ nó, để một lỗi chỉ được báo một lần. Trang không do trợ lý mở thì trả `null`.
   */
  claimFailure: (pathname: string) => { intent: NavigationIntent; retried: boolean } | null;
  /** Tải lại các truy vấn đang lỗi nếu người dùng vẫn đang ở trang lỗi đó; `false` khi đã rời trang (khi đó phải điều hướng lại). */
  retryFailedPage: (pathname: string, intent: NavigationIntent) => boolean;
}

const PLACEHOLDER_ORIGIN = "http://utask.local";

interface LastNavigation {
  pathname: string;
  intent: NavigationIntent;
  retried: boolean;
}

export function useAiNavigation(presentation: AiPresentation): AiNavigation {
  const navigate = useNavigate();
  const location = useLocation();
  const { user } = useAuth();
  const context = useAiPageContext();
  const live = useRef({ presentation, navigate, location, user, context });
  const queryClient = useQueryClient();
  const lastNavigation = useRef<LastNavigation | null>(null);

  useEffect(() => {
    live.current = { presentation, navigate, location, user, context };
  });

  const resolve = useCallback((intent: NavigationIntent, snapshot?: AiPageContext) => {
    const { user: currentUser, context: currentContext } = live.current;
    return resolveDestination(intent, createResolverEnv(currentUser, snapshot ?? currentContext));
  }, []);

  const go = useCallback(async (target: ReadyResolution, options?: { retried?: boolean }) => {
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
    lastNavigation.current = {
      pathname: new URL(target.path, PLACEHOLDER_ORIGIN).pathname,
      intent: { destinationId: target.destinationId, rawParams: target.pinned, focusTarget: target.focusTarget },
      retried: options?.retried === true,
    };
    void navigateTo(target.path, { state, replace });
  }, []);

  const isOpen = useCallback(() => live.current.presentation.isOpen, []);

  const claimFailure = useCallback((pathname: string) => {
    const last = lastNavigation.current;
    // Hết hạn theo đường dẫn, không theo đồng hồ: trang tải chậm vẫn được nhận khi người dùng còn đứng ở đó.
    if (!last || last.pathname !== pathname || live.current.location.pathname !== pathname) return null;
    lastNavigation.current = null;
    return { intent: last.intent, retried: last.retried };
  }, []);

  const retryFailedPage = useCallback(
    (pathname: string, intent: NavigationIntent) => {
      if (live.current.location.pathname !== pathname) return false;
      // Trang đang đứng vẫn là trang lỗi: tải lại đúng các truy vấn đã lỗi; lỗi lại thì trang báo lỗi mới (`retried`).
      lastNavigation.current = { pathname, intent, retried: true };
      void queryClient.refetchQueries({ type: "active", predicate: (query) => query.state.status === "error" });
      return true;
    },
    [queryClient],
  );

  return { resolve, go, isOpen, claimFailure, retryFailedPage };
}
