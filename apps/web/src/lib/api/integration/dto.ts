/** Kiểu dữ liệu của Integration Service (`contracts/api/integration-service-v1.yaml`). */

export type GitHubAccountStatusDto = "UNLINKED" | "LINKED" | "REVOKED";
export type GitHubAuthorizationStatusDto = "NOT_AUTHORIZED" | "ACTIVE" | "REAUTH_REQUIRED" | "REVOKED";

/** `AccountSnapshot`: mapping GitHub của chính người dùng, không có token. */
export interface GitHubAccountDto {
  user_id: string;
  status: GitHubAccountStatusDto;
  github_user_id: string | null;
  github_username: string | null;
  verified_at: string | null;
  linked_at: string | null;
  revoked_at: string | null;
  source_version: number;
  authorization_status: GitHubAuthorizationStatusDto;
}

export interface GitHubConsentStartDto {
  /** Địa chỉ `https://github.com/login/oauth/authorize?...`, đã gắn `state` một lần. */
  authorization_url: string;
  expires_at: string;
}

export interface GitHubInstallationDto {
  installation_id: string;
  app_id: string;
  account: { id: string; login: string; type: "User" | "Organization" };
  repository_selection: "all" | "selected";
  suspended_at: string | null;
}

export interface GitHubRepositoryDto {
  repository_id: string;
  name: string;
  full_name: string;
  private: boolean;
}

export interface GitHubPageDto<T> {
  items: T[];
  /** `null` ở trang cuối. */
  next_page: number | null;
}

export interface GitHubInstallationStartDto {
  installation_url: string;
  expires_at: string;
}

/** `PENDING_APPROVAL`: yêu cầu cài App đang chờ chủ tổ chức duyệt, chưa có quyền. */
export type GitHubInstallationCompleteDto =
  | ({ status: "ACTIVE" } & GitHubInstallationDto)
  | { status: "PENDING_APPROVAL"; installation_id: string };
