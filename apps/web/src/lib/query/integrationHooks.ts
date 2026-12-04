import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import { completeGitHubConsent, getGitHubAccount, revokeGitHubAccount, startGitHubConsent } from "@/lib/api/integration/endpoints";

function useUserId(): string {
  const { user } = useAuth();
  if (!user) throw new Error("Hook Integration chỉ dùng được khi đã đăng nhập.");
  return user.id;
}

/** Khóa theo người dùng: tài khoản GitHub là của riêng từng người và không được dùng chung giữa các phiên. */
export const integrationKeys = {
  all: (userId: string) => ["integration", userId] as const,
  account: (userId: string) => ["integration", userId, "account"] as const,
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
