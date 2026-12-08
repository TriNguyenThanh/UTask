import { useQuery } from "@tanstack/react-query";
import { useRef } from "react";

import { useAuth } from "@/features/auth/AuthProvider";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import {
  confirmGithubLink,
  deleteGithubLink,
  disconnectRepository,
  getGitHubActivity,
  getRepository,
  listTaskGithubLinks,
  selectRepository,
  type SelectRepositoryInput,
} from "@/lib/api/work/endpoints";
import { useRefetchingMutation } from "@/lib/query/workWriteHooks";

/** Backend xử lý kết nối nền; hỏi lại mỗi 2 giây, tối đa 30 giây rồi dừng để khỏi hỏi mãi. */
const POLL_MS = 2000;
const POLL_LIMIT_MS = 30_000;

function useUserId(): string {
  const { user } = useAuth();
  if (!user) throw new Error("Hook Work chỉ dùng được khi đã đăng nhập.");
  return user.id;
}

/** Nằm dưới `["work", userId]` nên lệnh ghi (`workKeys.all`) làm mới nó. */
export const workGithubKeys = {
  repository: (userId: string, projectId: string) => ["work", userId, "repository", projectId] as const,
  activity: (userId: string, projectId: string) => ["work", userId, "github-activity", projectId] as const,
  links: (userId: string, taskId: string) => ["work", userId, "github-links", taskId] as const,
};

export function useRepository(projectId: string, enabled = true) {
  const client = useApiClient();
  const userId = useUserId();
  const pendingSince = useRef<number | null>(null);
  return useQuery({
    queryKey: workGithubKeys.repository(userId, projectId),
    queryFn: () => getRepository(client, projectId),
    enabled,
    refetchInterval: (query) => {
      if (query.state.data?.status !== "PENDING") {
        pendingSince.current = null;
        return false;
      }
      pendingSince.current ??= Date.now();
      return Date.now() - pendingSince.current < POLL_LIMIT_MS ? POLL_MS : false;
    },
  });
}

export function useSelectRepository(projectId: string) {
  const client = useApiClient();
  return useRefetchingMutation((input: SelectRepositoryInput) => selectRepository(client, projectId, input));
}

export function useDisconnectRepository(projectId: string) {
  const client = useApiClient();
  return useRefetchingMutation((input: { expectedConnectionGeneration: number; idempotencyKey: string }) =>
    disconnectRepository(client, projectId, input));
}

/** Backend đã cache 45 giây cho trạng thái đã kết nối nên không cần hỏi dày hơn. */
export function useGitHubActivity(projectId: string) {
  const client = useApiClient();
  const userId = useUserId();
  return useQuery({
    queryKey: workGithubKeys.activity(userId, projectId),
    queryFn: () => getGitHubActivity(client, projectId),
    staleTime: 45_000,
  });
}

export function useTaskGitHubLinks(taskId: string) {
  const client = useApiClient();
  const userId = useUserId();
  return useQuery({
    queryKey: workGithubKeys.links(userId, taskId),
    queryFn: () => listTaskGithubLinks(client, taskId),
  });
}

/** `idempotencyKey` sinh một lần cho mỗi lần bấm xác nhận. */
export function useConfirmGitHubLink(taskId: string) {
  const client = useApiClient();
  return useRefetchingMutation((input: { linkId: string; idempotencyKey: string }) =>
    confirmGithubLink(client, taskId, input.linkId, input.idempotencyKey));
}

export function useDeleteGitHubLink(taskId: string) {
  const client = useApiClient();
  return useRefetchingMutation((linkId: string) => deleteGithubLink(client, taskId, linkId));
}
