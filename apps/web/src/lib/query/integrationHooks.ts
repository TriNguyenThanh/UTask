import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import {
  completeGitHubConsent,
  completeGitHubInstallation,
  getGitHubAccount,
  listGitHubInstallations,
  listGitHubRepositories,
  revokeGitHubAccount,
  startGitHubConsent,
  startGitHubInstallation,
} from "@/lib/api/integration/endpoints";

function useUserId(): string {
  const { user } = useAuth();
  if (!user) throw new Error("Hook Integration chỉ dùng được khi đã đăng nhập.");
  return user.id;
}

/** Khóa theo người dùng: tài khoản GitHub là của riêng từng người và không được dùng chung giữa các phiên. */
export const integrationKeys = {
  all: (userId: string) => ["integration", userId] as const,
  account: (userId: string) => ["integration", userId, "account"] as const,
  installations: (userId: string) => ["integration", userId, "installations"] as const,
  repositories: (userId: string, installationId: string) => ["integration", userId, "repositories", installationId] as const,
};

export function useGitHubAccount(enabled = true) {
  const client = useApiClient();
  const userId = useUserId();
  return useQuery({
    queryKey: integrationKeys.account(userId),
    queryFn: () => getGitHubAccount(client),
    enabled,
  });
}

export function useRevokeGitHubAccount() {
  const client = useApiClient();
  const userId = useUserId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => revokeGitHubAccount(client),
    onSuccess: (account) => queryClient.setQueryData(integrationKeys.account(userId), account),
  });
}

/** Trả địa chỉ GitHub; người gọi chuyển trình duyệt sang đó. */
export function useStartGitHubConsent() {
  const client = useApiClient();
  return useMutation({ mutationFn: () => startGitHubConsent(client) });
}

export function useCompleteGitHubConsent() {
  const client = useApiClient();
  const userId = useUserId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { code: string; state: string }) => completeGitHubConsent(client, input),
    onSuccess: (account) => queryClient.setQueryData(integrationKeys.account(userId), account),
  });
}

export function useStartGitHubInstallation() {
  const client = useApiClient();
  return useMutation({ mutationFn: () => startGitHubInstallation(client) });
}

export function useCompleteGitHubInstallation() {
  const client = useApiClient();
  const userId = useUserId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: Parameters<typeof completeGitHubInstallation>[1]) => completeGitHubInstallation(client, input),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: integrationKeys.installations(userId) }),
  });
}

/** Quyền thay đổi ở GitHub bất cứ lúc nào nên không cache lâu (`staleTime` 0). */
export function useGitHubInstallations(enabled: boolean) {
  const client = useApiClient();
  const userId = useUserId();
  return useQuery({
    queryKey: integrationKeys.installations(userId),
    queryFn: () => listGitHubInstallations(client),
    enabled,
    staleTime: 0,
  });
}

/** Repository của một installation, tải thêm theo `next_page`. */
export function useGitHubRepositories(installationId: string | null) {
  const client = useApiClient();
  const userId = useUserId();
  return useInfiniteQuery({
    queryKey: integrationKeys.repositories(userId, installationId ?? ""),
    queryFn: ({ pageParam }) => listGitHubRepositories(client, installationId as string, pageParam),
    initialPageParam: 1,
    getNextPageParam: (last) => last.next_page ?? undefined,
    enabled: installationId !== null,
    staleTime: 0,
  });
}
