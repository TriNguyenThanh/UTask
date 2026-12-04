import { githubErrorMessage, toGitHubIntegrationState } from "@/features/notifications/lib/githubAccount";
import type { GitHubIntegrationState } from "@/features/notifications/types";
import { ApiError } from "@/lib/api/errors";
import { isRealService } from "@/lib/config/services";
import { useGitHubAccount, useRevokeGitHubAccount } from "@/lib/query/integrationHooks";
import { useAccountSettings, useDisconnectGitHub } from "@/lib/query/studentFlowHooks";

export interface GitHubIntegrationSource {
  github: GitHubIntegrationState | undefined;
  isPending: boolean;
  isError: boolean;
  error: unknown;
  refetch: () => void;
  disconnect: (options: { onSuccess: () => void; onError: (error: unknown) => void }) => void;
  disconnectPending: boolean;
}

/** Nguồn trạng thái GitHub của trang: Integration khi `integrations` thật, ngược lại dữ liệu demo. */
export function useGitHubIntegration(): GitHubIntegrationSource {
  const real = isRealService("integrations");
  const demo = useAccountSettings(!real);
  const demoDisconnect = useDisconnectGitHub();
  const account = useGitHubAccount(real);
  const revoke = useRevokeGitHubAccount();

  if (real) {
    return {
      github: account.data ? toGitHubIntegrationState(account.data) : undefined,
      isPending: account.isPending,
      isError: account.isError,
      error: account.error ? new ApiError({ status: account.error instanceof ApiError ? account.error.status : 0, message: githubErrorMessage(account.error) }) : null,
      refetch: () => void account.refetch(),
      disconnect: (options) => revoke.mutate(undefined, options),
      disconnectPending: revoke.isPending,
    };
  }
  return {
    github: demo.data?.github,
    isPending: demo.isPending,
    isError: demo.isError,
    error: demo.error,
    refetch: () => void demo.refetch(),
    disconnect: (options) => demoDisconnect.mutate(undefined, options),
    disconnectPending: demoDisconnect.isPending,
  };
}
