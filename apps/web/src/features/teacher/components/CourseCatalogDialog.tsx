import { useId, useRef, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/features/auth/AuthProvider";
import { classErrorMessage } from "@/features/teacher/lib/classErrors";
import type { CourseDto } from "@/lib/api/classroom/dto";
import { ApiError } from "@/lib/api/errors";
import { newIdempotencyKey } from "@/lib/api/idempotency";
import { useCourseCatalog, usePatchCourse, useSetCourseArchived } from "@/lib/query/teacherClassHooks";

const CODE_MAX = 50;
const NAME_MAX = 200;

function courseErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) return "Bạn chỉ quản lý được môn học do mình tạo.";
  if (error instanceof ApiError && error.status === 404) return "Không tìm thấy môn học này. Danh sách đã được tải lại.";
  return classErrorMessage(error);
}

/**
 * Nút "Quản lý môn học": danh mục môn dùng chung. Mọi giảng viên xem được cả môn đã lưu trữ; chỉ người tạo môn
 * (hoặc quản trị viên) mới sửa, lưu trữ hoặc mở lại được, nên các nút ấy chỉ hiện ở môn của mình.
 */
export function CourseCatalogDialog() {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline">Quản lý môn học</Button>
      </DialogTrigger>
      <DialogContent className="flex max-h-[90vh] flex-col gap-4 overflow-hidden sm:max-w-2xl">
        <DialogHeader className="text-left">
          <DialogTitle>Môn học</DialogTitle>
          <DialogDescription>
            Môn đã lưu trữ không còn được chọn khi tạo lớp mới; các lớp đã có vẫn giữ nguyên.
          </DialogDescription>
        </DialogHeader>
        {open ? <CourseCatalog /> : null}
      </DialogContent>
    </Dialog>
  );
}

function CourseCatalog() {
  const { user } = useAuth();
  const catalog = useCourseCatalog();
  if (catalog.isPending) return <p className="text-sm text-muted-foreground">Đang tải danh sách môn học…</p>;
  if (catalog.isError) {
    return (
      <div role="alert" className="space-y-2 text-sm">
        <p>Không tải được danh sách môn học.</p>
        <Button size="sm" variant="outline" onClick={() => void catalog.refetch()}>
          Thử lại
        </Button>
      </div>
    );
  }
  if (catalog.data.length === 0) return <p className="text-sm text-muted-foreground">Chưa có môn học nào.</p>;
  const isAdmin = user?.roles.includes("SYSTEM_ADMIN") ?? false;
  return (
    <ul aria-label="Danh sách môn học" className="divide-y overflow-y-auto rounded-md border">
      {catalog.data.map((course) => (
        <CourseRow key={course.id} course={course} canManage={isAdmin || (!!user && course.created_by_id === user.id)} />
      ))}
    </ul>
  );
}

function CourseRow({ course, canManage }: Readonly<{ course: CourseDto; canManage: boolean }>) {
  const id = useId();
  const patch = usePatchCourse();
  const archive = useSetCourseArchived();
  const [editing, setEditing] = useState(false);
  const [code, setCode] = useState(course.code);
  const [name, setName] = useState(course.name);
  const [error, setError] = useState<string | null>(null);
  const intent = useRef<{ signature: string; key: string } | null>(null);
  const archived = course.archived_at !== null;
  const pending = patch.isPending || archive.isPending;

  function startEditing() {
    setCode(course.code);
    setName(course.name);
    setError(null);
    setEditing(true);
  }

  async function save() {
    const nextCode = code.trim();
    const nextName = name.trim();
    if (!nextCode || nextCode.length > CODE_MAX) return setError(`Mã môn cần từ 1 đến ${CODE_MAX} ký tự.`);
    if (!nextName || nextName.length > NAME_MAX) return setError(`Tên môn cần từ 1 đến ${NAME_MAX} ký tự.`);
    const fields = {
      ...(nextCode === course.code ? {} : { code: nextCode }),
      ...(nextName === course.name ? {} : { name: nextName }),
    };
    if (Object.keys(fields).length === 0) return setEditing(false);
    // Nội dung đổi là ý định mới nên đổi khóa; bấm lại cùng nội dung sau lỗi thì giữ khóa.
    const signature = JSON.stringify(fields);
    if (intent.current?.signature !== signature) intent.current = { signature, key: newIdempotencyKey() };
    setError(null);
    try {
      await patch.mutateAsync({ courseId: course.id, fields, idempotencyKey: intent.current.key });
      setEditing(false);
      toast.success("Đã lưu thông tin môn học.");
    } catch (failure) {
      setError(courseErrorMessage(failure));
    }
  }

  async function toggleArchived() {
    setError(null);
    try {
      await archive.mutateAsync({ courseId: course.id, archived: !archived, idempotencyKey: newIdempotencyKey() });
      toast.success(archived ? "Đã mở lại môn học." : "Đã lưu trữ môn học.");
    } catch (failure) {
      setError(courseErrorMessage(failure));
    }
  }

  return (
    <li className="space-y-2 p-3">
      {editing ? (
        <div className="grid gap-2 sm:grid-cols-[10rem_1fr]">
          <div className="space-y-1">
            <label htmlFor={`${id}-code`} className="text-xs font-medium text-muted-foreground">Mã môn</label>
            <Input id={`${id}-code`} value={code} maxLength={CODE_MAX} disabled={pending} onChange={(event) => setCode(event.target.value)} />
          </div>
          <div className="space-y-1">
            <label htmlFor={`${id}-name`} className="text-xs font-medium text-muted-foreground">Tên môn</label>
            <Input id={`${id}-name`} value={name} maxLength={NAME_MAX} disabled={pending} onChange={(event) => setName(event.target.value)} />
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{course.code}</span>
          <span className="text-muted-foreground">{course.name}</span>
          {archived ? <Badge variant="secondary">Đã lưu trữ</Badge> : null}
        </div>
      )}
      {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}
      {canManage ? (
        <div className="flex gap-2">
          {editing ? (
            <>
              <Button size="sm" disabled={pending} onClick={() => void save()}>
                {patch.isPending ? "Đang lưu…" : "Lưu"}
              </Button>
              <Button size="sm" variant="outline" disabled={pending} onClick={() => setEditing(false)}>
                Hủy
              </Button>
            </>
          ) : (
            <>
              <Button size="sm" variant="outline" disabled={pending} onClick={startEditing} aria-label={`Sửa môn ${course.code}`}>
                Sửa
              </Button>
              <Button size="sm" variant="outline" disabled={pending} onClick={() => void toggleArchived()} aria-label={`${archived ? "Mở lại" : "Lưu trữ"} môn ${course.code}`}>
                {archived ? "Mở lại" : "Lưu trữ"}
              </Button>
            </>
          )}
        </div>
      ) : null}
    </li>
  );
}
