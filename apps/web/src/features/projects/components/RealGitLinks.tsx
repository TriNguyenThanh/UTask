import { GitBranch, GitCommitHorizontal, GitPullRequest } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/feedback/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { githubErrorMessage } from "@/features/notifications/lib/githubAccount";
import { ApiError } from "@/lib/api/errors";
import { newIdempotencyKey } from "@/lib/api/idempotency";
import type { GitHubLinkDto } from "@/lib/api/work/dto";
import { useConfirmGitHubLink, useDeleteGitHubLink, useTaskGitHubLinks } from "@/lib/query/workGithubHooks";

const KIND = {
  BRANCH: { label: "Nhánh", Icon: GitBranch },
  COMMIT: { label: "Commit", Icon: GitCommitHorizontal },
  PULL_REQUEST: { label: "Pull Request", Icon: GitPullRequest },
} as const;

/** Lý do server nêu rõ khi từ chối nội dung; các lỗi khác dùng lời giải thích chung về GitHub. */
function linkErrorMessage(failure: unknown): string {
  if (failure instanceof ApiError && (failure.code === "VALIDATION_ERROR" || failure.code === "INVALID_OPERATION") && failure.message) {
    return failure.message;
  }
  return githubErrorMessage(failure);
}

function linkLabel(link: GitHubLinkDto): string {
  return link.github_title ?? link.github_ref_id;
}

function LinkTitle({ link }: Readonly<{ link: GitHubLinkDto }>) {
  const { Icon, label } = KIND[link.link_type];
  const body = (
    <>
      <Icon className="size-3.5 shrink-0" aria-hidden />
      <span className="truncate">{linkLabel(link)}</span>
    </>
  );
  const className = "inline-flex min-w-0 items-center gap-1.5 font-mono text-xs text-primary";
  // Chỉ mở liên kết http(s); giá trị khác hiện dạng chữ.
  return link.github_url && /^https?:\/\//i.test(link.github_url) ? (
    <a href={link.github_url} target="_blank" rel="noreferrer noopener" className={`${className} hover:underline`} title={`${label}: ${linkLabel(link)}`}>
      {body}
    </a>
  ) : (
    <span className={className} title={`${label}: ${linkLabel(link)}`}>{body}</span>
  );
}

/**
 * Liên kết GitHub của một task thật. Ứng viên `PENDING` do webhook phát hiện chưa được tính vào tiến độ
 * cho tới khi thành viên xác nhận; `CONFIRMED` đã được tính. Chỉ thành viên ghi được mới xác nhận và gỡ.
 */
export function RealGitLinks({ taskId, canWrite }: Readonly<{ taskId: string; canWrite: boolean }>) {
  const query = useTaskGitHubLinks(taskId);
  const confirm = useConfirmGitHubLink(taskId);
  const remove = useDeleteGitHubLink(taskId);
  const [removing, setRemoving] = useState<GitHubLinkDto | null>(null);
  const failure = confirm.error ?? remove.error;

  if (query.isPending) return <p className="text-xs text-muted-foreground">Đang tải liên kết…</p>;
  if (query.isError) return <p className="text-xs text-destructive" role="alert">Không tải được liên kết GitHub.</p>;
  if (query.data.length === 0) return <p className="text-xs text-muted-foreground">Chưa có liên kết mã nguồn.</p>;

  return (
    <div className="space-y-2">
      {failure ? <p className="text-xs text-destructive" role="alert">{linkErrorMessage(failure)}</p> : null}
      <ul className="space-y-1.5" aria-label="Liên kết GitHub">
        {query.data.map((link) => {
          const pending = link.confirmation_status === "PENDING";
          return (
            <li key={link.id} className="flex flex-wrap items-center gap-2 rounded-md border border-outline-subtle bg-card px-2 py-1.5">
              <LinkTitle link={link} />
              <Badge variant={pending ? "outline" : "secondary"}>{pending ? "Chờ xác nhận" : "Đã xác nhận"}</Badge>
              {canWrite ? (
                <span className="ml-auto flex gap-1">
                  {pending ? (
                    <Button
                      size="xs"
                      variant="outline"
                      disabled={confirm.isPending}
                      aria-label={`Xác nhận liên kết ${linkLabel(link)}`}
                      onClick={() => confirm.mutate({ linkId: link.id, idempotencyKey: newIdempotencyKey() })}
                    >
                      Xác nhận
                    </Button>
                  ) : null}
                  <Button size="xs" variant="ghost" className="text-destructive" aria-label={`Gỡ liên kết ${linkLabel(link)}`} onClick={() => setRemoving(link)}>
                    Gỡ
                  </Button>
                </span>
              ) : null}
            </li>
          );
        })}
      </ul>
      <ConfirmDialog
        open={removing !== null}
        title="Gỡ liên kết GitHub?"
        description={removing ? `"${linkLabel(removing)}" sẽ không còn gắn với công việc này.` : ""}
        confirmLabel="Gỡ liên kết"
        destructive
        pending={remove.isPending}
        onCancel={() => setRemoving(null)}
        onConfirm={() => removing && remove.mutate(removing.id, { onSettled: () => setRemoving(null) })}
      />
    </div>
  );
}
