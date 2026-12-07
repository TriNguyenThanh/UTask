import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/feedback/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { RepositoryPickerDialog } from "@/features/projects/components/RepositoryPickerDialog";
import { repositoryWriteErrorMessage } from "@/features/projects/lib/settingsErrors";
import { newIdempotencyKey } from "@/lib/api/idempotency";
import type { RepositoryStatusDto } from "@/lib/api/work/dto";
import { useDisconnectRepository, useRepository } from "@/lib/query/workGithubHooks";

const STATUS_LABEL: Record<RepositoryStatusDto, string> = {
  PENDING: "Đang xử lý",
  CONNECTED: "Đã kết nối",
  DISCONNECTED: "Chưa kết nối",
};

/** Repository GitHub của dự án: xem trạng thái; Trưởng nhóm chọn hoặc ngắt. Kết nối chạy nền nên trạng thái tự làm mới. */
export function ProjectRepositorySection({ projectId, canEdit }: Readonly<{ projectId: string; canEdit: boolean }>) {
  const repository = useRepository(projectId);
  const disconnect = useDisconnectRepository(projectId);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const data = repository.data;
  const status = data?.status ?? "DISCONNECTED";
  const connected = status === "CONNECTED" && data?.github_repo_owner && data.github_repo_name;

  function confirmDisconnect() {
    disconnect.mutate(
      { expectedConnectionGeneration: data?.command_generation ?? 0, idempotencyKey: newIdempotencyKey() },
      {
        onSuccess: () => toast.success("Đã gửi yêu cầu ngắt kết nối repository."),
        onSettled: () => setConfirmOpen(false),
      },
    );
  }

  return (
    <section className="rounded-md border bg-card" aria-labelledby="project-repository-heading">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
        <div>
          <h2 id="project-repository-heading" className="font-semibold">Repository GitHub</h2>
          <p className="text-xs text-muted-foreground">Repository mà dự án theo dõi commit và Pull Request.</p>
        </div>
        <Badge variant={status === "CONNECTED" ? "default" : "secondary"}>{STATUS_LABEL[status]}</Badge>
      </div>
      <div className="space-y-3 p-4 text-sm">
        {repository.isError ? <p className="text-destructive" role="alert">Không tải được trạng thái repository.</p> : null}
        {disconnect.error ? <p className="text-destructive" role="alert">{repositoryWriteErrorMessage(disconnect.error)}</p> : null}
        {connected ? (
          <p>
            <span className="font-medium">{data.github_repo_owner}/{data.github_repo_name}</span>
            {data.github_default_branch ? <span className="text-muted-foreground"> · nhánh {data.github_default_branch}</span> : null}
          </p>
        ) : status === "PENDING" ? (
          <p className="text-muted-foreground">Đang xử lý yêu cầu. Trạng thái sẽ tự cập nhật trong ít phút.</p>
        ) : (
          <p className="text-muted-foreground">Dự án chưa kết nối repository GitHub.</p>
        )}
        {canEdit ? (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" disabled={status === "PENDING" || !data} onClick={() => setPickerOpen(true)}>
              {connected ? "Đổi repository" : "Chọn repository"}
            </Button>
            {connected ? (
              <Button size="sm" variant="ghost" className="text-destructive" onClick={() => setConfirmOpen(true)}>
                Ngắt kết nối
              </Button>
            ) : null}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">Chỉ Trưởng nhóm được thay đổi repository khi dự án chưa lưu trữ.</p>
        )}
      </div>
      {canEdit ? (
        <>
          <RepositoryPickerDialog
            projectId={projectId}
            expectedGeneration={data?.command_generation ?? 0}
            open={pickerOpen}
            onOpenChange={setPickerOpen}
          />
          <ConfirmDialog
            open={confirmOpen}
            title="Ngắt kết nối repository?"
            description="Dự án sẽ ngừng theo dõi commit và Pull Request từ repository này. Các liên kết GitHub trên công việc vẫn được giữ."
            confirmLabel="Ngắt kết nối"
            destructive
            pending={disconnect.isPending}
            onConfirm={confirmDisconnect}
            onCancel={() => setConfirmOpen(false)}
          />
        </>
      ) : null}
    </section>
  );
}
