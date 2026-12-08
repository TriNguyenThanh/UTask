import { ApiError } from "@/lib/api/errors";
import type { ApiClient } from "@/lib/api/client";
import type {
  GitHubAccountDto,
  GitHubConsentStartDto,
  GitHubInstallationCompleteDto,
  GitHubInstallationDto,
  GitHubInstallationStartDto,
  GitHubPageDto,
  GitHubRepositoryDto,
} from "@/lib/api/integration/dto";

export const INTEGRATION_ROOT = "/api/integrations/api/v1/github";

/** Chưa liên kết vẫn là 200 với `UNLINKED`, không phải 404. */
export async function getGitHubAccount(client: ApiClient): Promise<GitHubAccountDto> {
  const { data } = await client.requestEnvelope<GitHubAccountDto>(`${INTEGRATION_ROOT}/account`);
  return data;
}

/** Thu hồi liên kết của chính người dùng; idempotent. */
export async function revokeGitHubAccount(client: ApiClient): Promise<GitHubAccountDto> {
  const { data } = await client.requestEnvelope<GitHubAccountDto>(`${INTEGRATION_ROOT}/account`, { method: "DELETE" });
  return data;
}

/** Bắt đầu liên kết tài khoản: trả địa chỉ GitHub để chuyển trình duyệt sang. */
export async function startGitHubConsent(client: ApiClient): Promise<GitHubConsentStartDto> {
  const { data } = await client.requestEnvelope<GitHubConsentStartDto>(`${INTEGRATION_ROOT}/authorizations/start`, {
    method: "POST",
  });
  if (!/^https:\/\/github\.com\/login\/oauth\/authorize\?/.test(data.authorization_url)) {
    throw new ApiError({ status: 503, message: "Địa chỉ kết nối GitHub không hợp lệ." });
  }
  return data;
}

/** `code` và `state` lấy nguyên từ địa chỉ GitHub gọi lại; `state` dùng một lần và gắn với phiên trình duyệt. */
export async function completeGitHubConsent(
  client: ApiClient,
  input: { code: string; state: string },
): Promise<GitHubAccountDto> {
  const { data } = await client.requestEnvelope<GitHubAccountDto>(`${INTEGRATION_ROOT}/authorizations/complete`, {
    method: "POST",
    body: input,
  });
  return data;
}

/** Bắt đầu cài GitHub App: trả địa chỉ GitHub để chuyển trình duyệt sang. */
export async function startGitHubInstallation(client: ApiClient): Promise<GitHubInstallationStartDto> {
  const { data } = await client.requestEnvelope<GitHubInstallationStartDto>(`${INTEGRATION_ROOT}/installations/start`, {
    method: "POST",
  });
  if (!/^https:\/\/github\.com\/apps\/[A-Za-z0-9-]+\/installations\/new\?/.test(data.installation_url)) {
    throw new ApiError({ status: 503, message: "Địa chỉ cài đặt GitHub không hợp lệ." });
  }
  return data;
}

/** `state`, `installation_id`, `setup_action` lấy nguyên từ địa chỉ GitHub gọi lại. */
export async function completeGitHubInstallation(
  client: ApiClient,
  input: { state: string; installationId: string; setupAction: "install" | "update" | "request" },
): Promise<GitHubInstallationCompleteDto> {
  const { data } = await client.requestEnvelope<GitHubInstallationCompleteDto>(`${INTEGRATION_ROOT}/installations/complete`, {
    method: "POST",
    body: { state: input.state, installation_id: input.installationId, setup_action: input.setupAction },
  });
  return data;
}

export async function listGitHubInstallations(client: ApiClient, page = 1): Promise<GitHubPageDto<GitHubInstallationDto>> {
  const { data } = await client.requestEnvelope<GitHubPageDto<GitHubInstallationDto>>(
    `${INTEGRATION_ROOT}/installations?page=${page}&per_page=100`,
  );
  return data;
}

export async function listGitHubRepositories(
  client: ApiClient,
  installationId: string,
  page = 1,
): Promise<GitHubPageDto<GitHubRepositoryDto>> {
  const { data } = await client.requestEnvelope<GitHubPageDto<GitHubRepositoryDto>>(
    `${INTEGRATION_ROOT}/installations/${encodeURIComponent(installationId)}/repositories?page=${page}&per_page=100`,
  );
  return data;
}
