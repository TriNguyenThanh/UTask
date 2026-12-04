import { ApiError } from "@/lib/api/errors";
import type { ApiClient } from "@/lib/api/client";
import type { GitHubAccountDto, GitHubConsentStartDto } from "@/lib/api/integration/dto";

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
  if (!data.authorization_url.startsWith("https://github.com/")) {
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
