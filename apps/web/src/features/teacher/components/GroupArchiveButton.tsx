import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { LifecycleReasonDialog } from "@/features/teacher/components/LifecycleReasonDialog";
import { lifecycleErrorMessage } from "@/features/teacher/lib/lifecycleErrors";
import type { ClassStatus } from "@/lib/api/classroom/dto";
import type { TeacherTeam } from "@/lib/api/teacherFlow";
import { useArchiveGroup } from "@/lib/query/classroomLifecycleHooks";

export function GroupArchiveButton({ team, classStatus }: Readonly<{ team: TeacherTeam; classStatus: ClassStatus }>) {
  const archive = useArchiveGroup(team.teamId);
  const [open, setOpen] = useState(false);
  if (team.version === undefined) return null;
  const version = team.version;
  return <>
    <Button type="button" variant="outline" className="mt-2 w-full" disabled={classStatus !== "OPEN"} title={classStatus === "OPEN" ? undefined : classStatus === "ARCHIVED" ? "Lớp đã lưu trữ" : "Lớp đã đóng"} aria-label={`Lưu trữ nhóm ${team.name}`} onClick={() => setOpen(true)}>Lưu trữ nhóm</Button>
    {open ? <LifecycleReasonDialog title={`Lưu trữ ${team.name}?`} description="Tất cả thành viên sẽ rời nhóm; yêu cầu gia nhập đang chờ được hủy. Lịch sử được giữ lại." confirmLabel="Lưu trữ nhóm" pending={archive.isPending} version={version} onClose={() => setOpen(false)} onConfirm={(reason, idempotencyKey) => archive.mutate({ version, reason, idempotencyKey }, {
      onSuccess: () => { toast.success("Đã lưu trữ nhóm."); setOpen(false); },
      onError: (error) => toast.error(lifecycleErrorMessage(error)),
    })} /> : null}
  </>;
}
