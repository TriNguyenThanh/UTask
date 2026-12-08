import { GitBranch, GitCommitHorizontal, GitPullRequest, TriangleAlert } from "lucide-react";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageSkeleton } from "@/components/feedback/PageSkeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useRealProjectContext } from "@/features/projects/components/RealProjectLayout";
import { formatDateTime } from "@/features/projects/lib/comments";
import type { GitHubActivityStatusDto, ProjectGitHubActivityDto } from "@/lib/api/work/dto";
import { useGitHubActivity } from "@/lib/query/workGithubHooks";

const PR_LABEL = { OPEN: "Đang mở", MERGED: "Đã merge", CLOSED: "Đã đóng" } as const;
const ISSUE_LABEL = { OPEN: "Đang mở", CLOSED: "Đã đóng" } as const;

const NOTICE: Partial<Record<GitHubActivityStatusDto, string>> = {
  PARTIAL: "Một phần dữ liệu GitHub chưa tải được nên danh sách có thể chưa đầy đủ.",
  STALE: "Dữ liệu GitHub đã cũ và chưa cập nhật được. Đang hiện lần đồng bộ gần nhất.",
  REAUTH_REQUIRED: "Quyền truy cập GitHub đã hết hạn nên chưa cập nhật được dữ liệu mới. Hãy kết nối lại tài khoản GitHub ở trang Tích hợp.",
};

/** Chỉ mở liên kết http(s); mọi giá trị khác hiện dạng chữ để không chạy `javascript:` từ dữ liệu bên ngoài. */
function ExternalTitle({ url, title }: Readonly<{ url: string; title: string }>) {
  if (!/^https?:\/\//i.test(url)) return <span className="min-w-0 flex-1 truncate">{title}</span>;
  return (
    <a href={url} target="_blank" rel="noreferrer" className="min-w-0 flex-1 truncate text-primary hover:underline">
      {title}
    </a>
  );
}

function LinkedTasks({ count }: Readonly<{ count: number }>) {
  return count > 0 ? <Badge variant="secondary">{`Gắn với ${count} công việc`}</Badge> : null;
}

function Section({ title, icon, empty, children }: Readonly<{ title: string; icon: React.ReactNode; empty: string; children: React.ReactNode[] }>) {
  return (
    <section className="rounded-md border bg-card" aria-label={title}>
      <h2 className="flex items-center gap-2 border-b px-4 py-3 text-sm font-semibold">
        {icon}
        {title}
      </h2>
      {children.length === 0 ? (
        <p className="p-4 text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="divide-y">{children}</ul>
      )}
    </section>
  );
}

function ActivityBody({ data }: Readonly<{ data: ProjectGitHubActivityDto }>) {
  const notice = NOTICE[data.status];
  return (
    <>
      <header className="flex flex-wrap items-center gap-3 rounded-md border bg-card px-4 py-3">
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold">
            {data.repo_owner}/{data.repo_name}
          </p>
          <p className="text-xs text-muted-foreground">
            Nhánh mặc định {data.default_branch ?? "—"}
            {data.synced_at ? ` · đồng bộ ${formatDateTime(data.synced_at)}` : ""}
          </p>
        </div>
        <Badge>{`${data.open_pull_requests_count} Pull Request đang mở`}</Badge>
      </header>
      {notice ? (
        <p className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900" role="status">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            {notice}{" "}
            {data.status === "REAUTH_REQUIRED" ? <Link className="font-medium underline" to="/settings/integrations">Mở trang Tích hợp</Link> : null}
          </span>
        </p>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Pull Request" icon={<GitPullRequest className="size-4" aria-hidden />} empty="Chưa có Pull Request nào.">
          {data.pull_requests.map((pr) => (
            <li key={pr.id} className="flex flex-wrap items-center gap-2 px-4 py-2 text-sm">
              <ExternalTitle url={pr.url} title={pr.title} />
              <LinkedTasks count={pr.linked_task_ids.length} />
              <Badge variant="outline">{PR_LABEL[pr.status]}</Badge>
            </li>
          ))}
        </Section>
        <Section title="Nhánh" icon={<GitBranch className="size-4" aria-hidden />} empty="Chưa có nhánh nào.">
          {data.branches.map((branch) => (
            <li key={branch.name} className="flex flex-wrap items-center gap-2 px-4 py-2 text-sm">
              <ExternalTitle url={branch.url} title={branch.name} />
              <LinkedTasks count={branch.linked_task_ids.length} />
            </li>
          ))}
        </Section>
        <Section title="Commit" icon={<GitCommitHorizontal className="size-4" aria-hidden />} empty="Chưa có commit nào.">
          {data.commits.map((commit) => (
            <li key={commit.id} className="flex flex-wrap items-center gap-2 px-4 py-2 text-sm">
              <ExternalTitle url={commit.url} title={commit.title} />
              <LinkedTasks count={commit.linked_task_ids.length} />
              <span className="text-xs text-muted-foreground">{formatDateTime(commit.occurred_at)}</span>
            </li>
          ))}
        </Section>
        <Section title="Issue trên GitHub" icon={<GitBranch className="size-4" aria-hidden />} empty="Chưa có issue nào.">
          {data.issues.map((issue) => (
            <li key={issue.id} className="flex flex-wrap items-center gap-2 px-4 py-2 text-sm">
              <ExternalTitle url={issue.url} title={issue.title} />
              <Badge variant="outline">{ISSUE_LABEL[issue.status]}</Badge>
            </li>
          ))}
        </Section>
      </div>
    </>
  );
}

/** Tab Code ở chế độ thật: hoạt động repository do Work tổng hợp, đủ sáu trạng thái kết nối. */
export function RealProjectCode() {
  const { projectId, shell } = useRealProjectContext();
  const query = useGitHubActivity(projectId);

  if (query.isPending) return <PageSkeleton />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;

  const data = query.data;
  return (
    <div className="space-y-4 p-4 md:p-6">
      {data.status === "DISCONNECTED" ? (
        <EmptyState
          title="Dự án chưa kết nối repository GitHub"
          description={shell.canEdit ? "Chọn repository ở phần cài đặt dự án để xem commit, nhánh và Pull Request tại đây." : "Trưởng nhóm cần kết nối repository GitHub để dự án có dữ liệu mã nguồn."}
          action={
            shell.canEdit ? (
              <Button asChild size="sm" variant="outline">
                <Link to={`/projects/${projectId}/settings`}>Mở cài đặt dự án</Link>
              </Button>
            ) : undefined
          }
        />
      ) : data.status === "PENDING" ? (
        <EmptyState title="Đang kết nối repository" description="Hệ thống đang xử lý yêu cầu kết nối. Hãy tải lại trang sau ít phút." />
      ) : (
        <ActivityBody data={data} />
      )}
    </div>
  );
}
