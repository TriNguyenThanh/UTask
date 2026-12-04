import { ApiError } from "@/lib/api/errors";
import type { GitHubAccountDto } from "@/lib/api/integration/dto";
import type { GitHubIntegrationState } from "@/features/notifications/types";

/**
 * Chuyển tài khoản của Integration sang trạng thái hiển thị. `REAUTH_REQUIRED` là đã liên kết nhưng
 * quyền truy cập hết hạn; mọi trạng thái còn lại không dùng được đều là chưa kết nối.
 * Integration không cho biết số repository đã liên kết nên `linkedRepositoryCount` là `null`.
 */
export function toGitHubIntegrationState(account: GitHubAccountDto): GitHubIntegrationState {
  const linked = account.status === "LINKED" && account.github_username !== null;
  const reauth = linked && account.authorization_status === "REAUTH_REQUIRED";
  return {
    status: !linked ? "disconnected" : reauth ? "token-expired" : "connected",
    username: linked ? account.github_username : null,
    profileUrl: linked ? `https://github.com/${account.github_username}` : null,
    lastSyncedAt: linked ? account.verified_at : null,
    linkedRepositoryCount: null,
  };
}

/** Thông báo cho lỗi của Integration/GitHub; không nhắc tên service hay mã lỗi nội bộ. */
export function githubErrorMessage(error: unknown): string {
  const fallback = "Không thực hiện được thao tác GitHub. Vui lòng thử lại.";
  if (!(error instanceof ApiError)) return fallback;
  switch (error.status) {
    case 0:
      return "Mất kết nối đến máy chủ. Vui lòng thử lại.";
    case 401:
      return "Phiên đăng nhập đã hết hạn.";
    case 403:
      return "GitHub chưa cấp quyền cần thiết. Hãy kết nối lại và chấp nhận các quyền được yêu cầu.";
    case 404:
      return "Không tìm thấy mục cần dùng trên GitHub.";
    case 409:
      return "Phiên kết nối GitHub không còn hiệu lực hoặc tài khoản đang được liên kết ở nơi khác. Hãy kết nối lại.";
    case 429:
      return "GitHub đang giới hạn số yêu cầu. Hãy thử lại sau ít phút.";
    case 503:
      return "Chưa kết nối được tới GitHub lúc này. Vui lòng thử lại sau.";
    default:
      return fallback;
  }
}
