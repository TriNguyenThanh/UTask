import type { ApiClient } from "@/lib/api/client";
import type { GitHubLinkDto, ProjectGitHubActivityDto, RepositoryDto } from "@/lib/api/work/dto";
import { ROOT } from "@/lib/api/work/endpoints.shared";

const repository = (projectId: string) => `${ROOT}/projects/${encodeURIComponent(projectId)}/github/repository/`;

export async function getRepository(client: ApiClient, projectId: string): Promise<RepositoryDto> {
  const { data } = await client.requestEnvelope<RepositoryDto>(repository(projectId));
  return data;
}

export interface SelectRepositoryInput {
  githubRepoId: string;
  /**
   * Giá trị `command_generation` của `Repository` (không phải `connection_generation`): backend so với thế hệ lệnh
   * lớn nhất của dự án và trả 409 `VERSION_CONFLICT` khi lệch, để không ghi đè kết nối người khác vừa đổi.
   */
  expectedConnectionGeneration: number;
  /** Một khóa cho một ý định chọn; dùng làm cả `Idempotency-Key` lẫn `operation_id`. */
  idempotencyKey: string;
}

/** Trả `202`: kết nối chạy nền, trạng thái `PENDING` cho tới khi xong. */
export async function selectRepository(client: ApiClient, projectId: string, input: SelectRepositoryInput) {
  const { data } = await client.requestEnvelope<RepositoryDto>(repository(projectId), {
    method: "POST",
    idempotencyKey: input.idempotencyKey,
    body: {
      github_repo_id: input.githubRepoId,
      operation_id: input.idempotencyKey,
      expected_connection_generation: input.expectedConnectionGeneration,
    },
  });
  return data;
}

/**
 * Ngắt kết nối repository; cũng chạy nền (`202`). Backend bắt buộc `operation_id` và `expected_connection_generation`
 * trong body (`DisconnectRepositorySerializer`), thiếu thì 400. `operation_id` dùng cùng khóa với `Idempotency-Key`.
 */
export async function disconnectRepository(
  client: ApiClient,
  projectId: string,
  input: { expectedConnectionGeneration: number; idempotencyKey: string },
) {
  const { data } = await client.requestEnvelope<RepositoryDto>(repository(projectId), {
    method: "DELETE",
    idempotencyKey: input.idempotencyKey,
    body: {
      operation_id: input.idempotencyKey,
      expected_connection_generation: input.expectedConnectionGeneration,
    },
  });
  return data;
}

/** Hoạt động gần nhất của repository; chưa kết nối vẫn là 200 với `DISCONNECTED`. */
export async function getGitHubActivity(client: ApiClient, projectId: string): Promise<ProjectGitHubActivityDto> {
  const { data } = await client.requestEnvelope<ProjectGitHubActivityDto>(
    `${ROOT}/projects/${encodeURIComponent(projectId)}/github/activity/`,
  );
  return data;
}

const links = (taskId: string) => `${ROOT}/tasks/${encodeURIComponent(taskId)}/github-links/`;

export async function listTaskGithubLinks(client: ApiClient, taskId: string): Promise<GitHubLinkDto[]> {
  const { data } = await client.requestEnvelope<GitHubLinkDto[]>(links(taskId));
  return data;
}

/** Xác nhận ứng viên `PENDING`; backend từ chối khi người liên kết chưa xác minh tài khoản GitHub. */
export async function confirmGithubLink(client: ApiClient, taskId: string, linkId: string, idempotencyKey: string) {
  const { data } = await client.requestEnvelope<GitHubLinkDto>(`${links(taskId)}${encodeURIComponent(linkId)}/confirm/`, {
    method: "POST",
    idempotencyKey,
  });
  return data;
}

export async function deleteGithubLink(client: ApiClient, taskId: string, linkId: string) {
  const { data } = await client.requestEnvelope<{ unlinked_id: string }>(`${links(taskId)}${encodeURIComponent(linkId)}/`, {
    method: "DELETE",
  });
  return data;
}
