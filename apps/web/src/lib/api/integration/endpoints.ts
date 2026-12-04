import type { ApiClient } from "@/lib/api/client";
import type { GitHubAccountDto } from "@/lib/api/integration/dto";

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
