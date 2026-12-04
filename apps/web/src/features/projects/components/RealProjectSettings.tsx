import { useState } from "react";

import { Button } from "@/components/ui/button";
import { LabelManagerDialog } from "@/features/projects/components/LabelManagerDialog";
import { ProjectRepositorySection } from "@/features/projects/components/ProjectRepositorySection";
import { ProjectStatesSection } from "@/features/projects/components/ProjectStatesSection";
import { useRealProjectContext } from "@/features/projects/components/RealProjectLayout";
import { isRealService } from "@/lib/config/services";

/**
 * Cài đặt dự án của Work thật: trạng thái và nhãn do Trưởng nhóm quản lý. Thành viên đồng bộ từ
 * nhóm lớp học nên xem ở trang Thông tin; khóa AI của dự án chưa có trong hệ thống.
 */
export function RealProjectSettings() {
  const { projectId, shell } = useRealProjectContext();
  const [labelsOpen, setLabelsOpen] = useState(false);
  const canEdit = shell.canEdit;

  return (
    <div className="space-y-6 p-4 md:p-6">
      <ProjectStatesSection projectId={projectId} canEdit={canEdit} />

      <section className="rounded-md border bg-card" aria-labelledby="project-labels-heading">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
          <div>
            <h2 id="project-labels-heading" className="font-semibold">Nhãn</h2>
            <p className="text-xs text-muted-foreground">Nhãn dùng để phân loại công việc trong dự án.</p>
          </div>
          {canEdit ? (
            <Button size="sm" variant="outline" onClick={() => setLabelsOpen(true)}>
              Quản lý nhãn
            </Button>
          ) : null}
        </div>
        <p className="p-4 text-xs text-muted-foreground">
          {canEdit ? "Thêm, đổi tên, đổi màu hoặc xóa nhãn. Xóa nhãn sẽ gỡ nó khỏi mọi công việc." : "Chỉ Trưởng nhóm được quản lý nhãn khi dự án chưa lưu trữ."}
        </p>
        <LabelManagerDialog projectId={projectId} open={labelsOpen} onOpenChange={setLabelsOpen} />
      </section>

      {isRealService("integrations") ? <ProjectRepositorySection projectId={projectId} canEdit={canEdit} /> : null}

      <section className="rounded-md border bg-card">
        <div className="border-b px-4 py-3">
          <h2 className="font-semibold">Khóa AI của dự án</h2>
        </div>
        <p className="p-4 text-xs text-muted-foreground">
          Việc cấu hình khóa AI cho dự án chưa khả dụng. Thành viên nhóm xem ở trang Thông tin dự án.
        </p>
      </section>
    </div>
  );
}
