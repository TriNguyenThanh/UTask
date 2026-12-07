import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { githubErrorMessage } from "@/features/notifications/lib/githubAccount";
import { rememberGitHubReturnPath } from "@/features/notifications/lib/githubReturn";
import { repositoryWriteErrorMessage } from "@/features/projects/lib/settingsErrors";
import { newIdempotencyKey } from "@/lib/api/idempotency";
import { redirectToExternal } from "@/lib/navigation/externalRedirect";
import {
  useGitHubAccount,
  useGitHubInstallations,
  useGitHubRepositories,
  useStartGitHubInstallation,
} from "@/lib/query/integrationHooks";
import { useSelectRepository } from "@/lib/query/workGithubHooks";

const SELECT_CLASS = "h-9 w-full rounded-md border border-input bg-background px-2 text-sm";

/**
 * Chọn repository GitHub cho dự án (Trưởng nhóm): tài khoản GitHub của chính người chọn, rồi installation của
 * GitHub App, rồi repository. Chưa có installation thì dẫn sang GitHub để cài App.
 */
export function RepositoryPickerDialog({
  projectId,
  expectedGeneration,
  open,
  onOpenChange,
}: Readonly<{ projectId: string; expectedGeneration: number; open: boolean; onOpenChange: (open: boolean) => void }>) {
  const account = useGitHubAccount(open);
  const linked = account.data?.status === "LINKED" && account.data.authorization_status === "ACTIVE";
  const installations = useGitHubInstallations(open && linked);
  const [chosen, setChosen] = useState<string | null>(null);
  const installationId = chosen ?? installations.data?.items[0]?.installation_id ?? null;
  const repositories = useGitHubRepositories(open && linked ? installationId : null);
  const startInstall = useStartGitHubInstallation();
  const select = useSelectRepository(projectId);

  const repos = repositories.data?.pages.flatMap((page) => page.items) ?? [];
  const loadError = account.error ?? installations.error ?? repositories.error;

  function install() {
    startInstall.mutate(undefined, {
      onSuccess: (result) => {
        rememberGitHubReturnPath(`/projects/${projectId}/settings`);
        redirectToExternal(result.installation_url);
      },
      onError: (error) => toast.error(githubErrorMessage(error)),
    });
  }

  function choose(repositoryId: string) {
    select.mutate(
      { githubRepoId: repositoryId, expectedConnectionGeneration: expectedGeneration, idempotencyKey: newIdempotencyKey() },
      {
        onSuccess: () => {
          toast.success("Đã gửi yêu cầu kết nối repository. Hệ thống đang xử lý.");
          onOpenChange(false);
        },
      },
    );
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Chọn repository GitHub</DialogTitle>
          <DialogDescription>Chọn repository của dự án trong các tài khoản đã cài ứng dụng UTask trên GitHub.</DialogDescription>
        </DialogHeader>

        {select.error ? (
          <p className="text-sm text-destructive" role="alert">{repositoryWriteErrorMessage(select.error)}</p>
        ) : null}
        {loadError ? (
          <p className="text-sm text-destructive" role="alert">{githubErrorMessage(loadError)}</p>
        ) : null}

        {account.isPending ? <p className="text-sm text-muted-foreground">Đang kiểm tra tài khoản GitHub…</p> : null}

        {account.data && !linked ? (
          <div className="space-y-2 text-sm">
            <p>Bạn chưa kết nối tài khoản GitHub, hoặc quyền truy cập đã hết hạn.</p>
            <Button asChild size="sm">
              <Link to="/settings/integrations">Kết nối GitHub</Link>
            </Button>
          </div>
        ) : null}

        {linked && installations.data && installations.data.items.length === 0 ? (
          <div className="space-y-2 text-sm">
            <p>Chưa có tài khoản GitHub nào cài ứng dụng UTask.</p>
            <Button size="sm" onClick={install} disabled={startInstall.isPending}>
              Cài ứng dụng trên GitHub
            </Button>
          </div>
        ) : null}

        {linked && installations.data && installations.data.items.length > 0 ? (
          <div className="space-y-3">
            <label className="block space-y-1 text-sm">
              <span className="font-medium">Tài khoản GitHub</span>
              <select className={SELECT_CLASS} value={installationId ?? ""} onChange={(event) => setChosen(event.target.value)}>
                {installations.data.items.map((item) => (
                  <option key={item.installation_id} value={item.installation_id}>
                    {item.account.login}
                  </option>
                ))}
              </select>
            </label>
            <ul className="max-h-64 space-y-1 overflow-y-auto" aria-label="Danh sách repository">
              {repositories.isPending ? <li className="text-xs text-muted-foreground">Đang tải repository…</li> : null}
              {repositories.data && repos.length === 0 ? (
                <li className="text-xs text-muted-foreground">Tài khoản này chưa cấp quyền cho repository nào.</li>
              ) : null}
              {repos.map((repo) => (
                <li key={repo.repository_id} className="flex items-center gap-2 text-sm">
                  <span className="min-w-0 flex-1 truncate">{repo.full_name}</span>
                  {repo.private ? <span className="text-xs text-muted-foreground">Riêng tư</span> : null}
                  <Button
                    type="button"
                    size="xs"
                    variant="outline"
                    disabled={select.isPending}
                    aria-label={`Chọn ${repo.full_name}`}
                    onClick={() => choose(repo.repository_id)}
                  >
                    Chọn
                  </Button>
                </li>
              ))}
            </ul>
            {repositories.hasNextPage ? (
              <Button type="button" size="sm" variant="ghost" onClick={() => void repositories.fetchNextPage()} disabled={repositories.isFetchingNextPage}>
                Tải thêm
              </Button>
            ) : null}
            <Button type="button" size="sm" variant="ghost" onClick={install} disabled={startInstall.isPending}>
              Thêm tài khoản hoặc cấp quyền cho repository khác
            </Button>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
