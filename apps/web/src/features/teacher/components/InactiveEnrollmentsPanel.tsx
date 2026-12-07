import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { PageSkeleton } from "@/components/feedback/PageSkeleton";
import { LifecycleReasonDialog } from "@/features/teacher/components/LifecycleReasonDialog";
import { TeacherQueryError } from "@/features/teacher/components/shared";
import { lifecycleErrorMessage } from "@/features/teacher/lib/lifecycleErrors";
import type { EnrollmentDto } from "@/lib/api/classroom/dto";
import { useInactiveEnrollments, useReactivateEnrollment } from "@/lib/query/classroomLifecycleHooks";

export function InactiveEnrollmentsPanel({ classId, canReactivate }: Readonly<{ classId: string; canReactivate: boolean }>) {
  const enrollments = useInactiveEnrollments(classId);
  const reactivate = useReactivateEnrollment(classId);
  const [selected, setSelected] = useState<EnrollmentDto | null>(null);
  if (enrollments.isPending) return <PageSkeleton label="Đang tải sinh viên đã rời lớp" />;
  if (enrollments.isError) return <TeacherQueryError error={enrollments.error} onRetry={() => void enrollments.refetch()} />;
  if (!enrollments.data.length) return null;
  return <section aria-label="Sinh viên đã rời hoặc bị loại" className="space-y-3 rounded-lg border p-4">
    <h2 className="font-semibold">Sinh viên đã rời hoặc bị loại</h2>
    <ul className="divide-y">{enrollments.data.map((enrollment) => <li key={enrollment.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
      <span>{enrollment.profile?.display_name || enrollment.profile?.email || "Sinh viên"} · {enrollment.status === "LEFT" ? "Đã rời lớp" : "Đã bị loại"}</span>
      <Button type="button" variant="outline" disabled={!canReactivate} onClick={() => setSelected(enrollment)}>Khôi phục ghi danh<span className="sr-only"> {enrollment.profile?.display_name || enrollment.profile?.email || "sinh viên này"}</span></Button>
    </li>)}</ul>
    {selected ? <LifecycleReasonDialog title="Khôi phục ghi danh?" description="Sinh viên được vào lại lớp, nhưng không tự động trở lại nhóm cũ." confirmLabel="Khôi phục ghi danh" pending={reactivate.isPending} onClose={() => setSelected(null)} onConfirm={(reason, idempotencyKey) => reactivate.mutate({ enrollmentId: selected.id, reason, idempotencyKey }, {
      onSuccess: () => { toast.success("Đã khôi phục ghi danh sinh viên."); setSelected(null); },
      onError: (error) => toast.error(lifecycleErrorMessage(error)),
    })} /> : null}
  </section>;
}
