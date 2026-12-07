import type { DestinationId, FocusTargetId } from "@/features/ai-assistant/navigation/destinations";

/** Metadata đi kèm một lần điều hướng của trợ lý, đọc lại bởi bộ theo dõi focus ở trang đích. Không chứa selector, script hay URL. */
export interface AiNavigationRequest {
  requestId: string;
  destinationId: DestinationId;
  focusTarget?: FocusTargetId;
}

export interface AiNavigationState {
  aiNavigation: AiNavigationRequest;
  /** Chỉ có khi mở công việc bằng `?issue=` ngay trong route đang đứng: để đóng panel bằng `navigate(-1)` như `useIssueParam`. */
  issueOpenedInApp?: true;
}

export interface AiNavigationOptions {
  state: AiNavigationState;
  replace: boolean;
}

const PLACEHOLDER_ORIGIN = "http://utask.local";

/**
 * Router state và kiểu thay đổi lịch sử cho một lần điều hướng của trợ lý (kế hoạch mục 7.3 bước 4). Không sao chép state của
 * trang nguồn: state thuộc về một mục lịch sử cụ thể, mang sang trang đích sẽ kéo theo metadata không liên quan.
 * Deep link `?issue=` trong cùng route thêm `issueOpenedInApp`, và thay mục hiện tại khi trang đã mở một công việc.
 */
export function buildAiNavigationState(
  request: AiNavigationRequest,
  targetPath: string,
  current: Readonly<{ pathname: string; search: string }>,
): AiNavigationOptions {
  const target = new URL(targetPath, PLACEHOLDER_ORIGIN);
  const isIssueInSameRoute = target.pathname === current.pathname && target.searchParams.has("issue");
  if (!isIssueInSameRoute) return { state: { aiNavigation: request }, replace: false };
  return {
    state: { aiNavigation: request, issueOpenedInApp: true },
    replace: new URLSearchParams(current.search).has("issue"),
  };
}
