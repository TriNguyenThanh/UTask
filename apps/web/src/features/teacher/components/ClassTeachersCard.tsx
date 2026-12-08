import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/feedback/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { classErrorMessage } from "@/features/teacher/lib/classErrors";
import { ApiError } from "@/lib/api/errors";
import type { UserSearchDto } from "@/lib/api/identity/dto";
import { newIdempotencyKey } from "@/lib/api/idempotency";
import type { ClassroomCourseDetail } from "@/lib/api/teacherFlow";
import { useAssignTeacher, useUserSearch } from "@/lib/query/teacherClassHooks";

type Confirm =
  | { kind: "add"; user: UserSearchDto; key: string }
  | { kind: "remove"; userId: string; name: string; version: number; key: string };

/**
 * Thêm và gỡ giảng viên đồng phụ trách.
 * Tìm theo email/tên với debounce 300ms; không còn nhập UUID thủ công.
 * Vô hiệu khi lớp không còn ở trạng thái OPEN.
 */
export function ClassTeachersCard({ course }: Readonly<{ course: ClassroomCourseDetail }>) {
  const assign = useAssignTeacher(course.courseId);
  const [query, setQuery] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [showDropdown, setShowDropdown] = useState(false);
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const debounceRef = useRef<ReturnType<typeof setTimeout>>();
  const search = useUserSearch(debouncedQ);

  const isOpen = course.classroom.status === "OPEN";
  const disabledReason =
    course.classroom.status === "CLOSED"
      ? "Lớp đã đóng"
      : course.classroom.status === "ARCHIVED"
        ? "Lớp đã lưu trữ"
        : null;

  useEffect(() => {
    clearTimeout(debounceRef.current);
    if (query.trim().length >= 2) {
      debounceRef.current = setTimeout(() => {
        setDebouncedQ(query.trim());
        setShowDropdown(true);
      }, 300);
    } else {
      setDebouncedQ("");
      setShowDropdown(false);
    }
    return () => { clearTimeout(debounceRef.current); };
  }, [query]);

  function selectUser(user: UserSearchDto) {
    setConfirm({ kind: "add", user, key: newIdempotencyKey() });
    setQuery("");
    setDebouncedQ("");
    setShowDropdown(false);
  }

  function askRemove(userId: string, name: string) {
    setConfirm({ kind: "remove", userId, name, version: course.classroom.version, key: newIdempotencyKey() });
  }

  function runConfirm() {
    if (!confirm) return;

    if (confirm.kind === "add") {
      assign.mutate(
        { version: course.classroom.version, userId: confirm.user.id, role: "CO_TEACHER", status: "ACTIVE", idempotencyKey: confirm.key },
        {
          onSuccess: () => { toast.success(`Đã thêm ${confirm.user.display_name} vào lớp.`); setConfirm(null); },
          onError: (error) => { toast.error(classErrorMessage(error)); setConfirm(null); },
        },
      );
    } else {
      assign.mutate(
        { version: confirm.version, userId: confirm.userId, role: "CO_TEACHER", status: "LEFT", idempotencyKey: confirm.key },
        {
          onSuccess: () => { toast.success(`Đã gỡ ${confirm.name} khỏi lớp.`); setConfirm(null); },
          onError: (error) => { toast.error(classErrorMessage(error)); setConfirm(null); },
        },
      );
    }
  }

  const confirmTitle = confirm?.kind === "add" ? "Thêm giảng viên vào lớp?" : "Gỡ giảng viên khỏi lớp?";
  const confirmDesc =
    confirm?.kind === "add"
      ? `${confirm.user.display_name} (${confirm.user.email}) sẽ là giảng viên đồng phụ trách.`
      : confirm?.kind === "remove"
        ? `${confirm.name} sẽ bị gỡ khỏi lớp.`
        : "";

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Giảng viên phụ trách</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <ul className="space-y-1 text-sm">
          {course.instructors.map((instructor) => (
            <li key={instructor.userId} className="flex items-center gap-2">
              {instructor.name}
              {instructor.isOwner ? (
                <Badge variant="secondary">Phụ trách chính</Badge>
              ) : (
                isOpen && (
                  <Button
                    variant="ghost"
                    size="sm"
                    className="h-auto px-2 py-0.5 text-xs text-destructive hover:bg-destructive/10 hover:text-destructive"
                    disabled={assign.isPending}
                    onClick={() => askRemove(instructor.userId, instructor.name)}
                  >
                    Gỡ
                  </Button>
                )
              )}
            </li>
          ))}
        </ul>

        <div className="space-y-2 border-t pt-4">
          <Label htmlFor="teacher-search">Thêm giảng viên đồng phụ trách</Label>
          {disabledReason ? (
            <p className="text-xs text-muted-foreground">{disabledReason} — không thể thêm giảng viên.</p>
          ) : (
            <div className="relative max-w-md">
              <Input
                id="teacher-search"
                type="search"
                placeholder="Tìm theo tên hoặc email (tối thiểu 2 ký tự)"
                value={query}
                disabled={!isOpen}
                onChange={(e) => setQuery(e.target.value)}
                onBlur={() => setTimeout(() => setShowDropdown(false), 150)}
                onFocus={() => debouncedQ.length >= 2 && setShowDropdown(true)}
                autoComplete="off"
              />
              {showDropdown && (
                <div className="absolute z-10 mt-1 w-full rounded-lg border bg-popover shadow-md">
                  {search.isPending && (
                    <p className="px-3 py-2 text-xs text-muted-foreground">Đang tìm kiếm…</p>
                  )}
                  {search.isError && (
                    <p className="px-3 py-2 text-xs text-destructive">
                      {search.error instanceof ApiError && search.error.status === 403
                        ? "Bạn không có quyền tìm kiếm người dùng."
                        : search.error instanceof ApiError && search.error.status === 429
                          ? "Quá nhiều yêu cầu. Vui lòng thử lại sau."
                          : "Không tìm kiếm được. Vui lòng thử lại."}
                    </p>
                  )}
                  {search.isSuccess && search.data.length === 0 && (
                    <p className="px-3 py-2 text-xs text-muted-foreground">Không tìm thấy giảng viên nào.</p>
                  )}
                  {search.isSuccess && search.data.length > 0 && (
                    <ul>
                      {search.data.map((user) => (
                        <li key={user.id}>
                          <button
                            type="button"
                            className="w-full px-3 py-2 text-left text-sm hover:bg-accent focus:bg-accent focus:outline-none"
                            onMouseDown={(e) => { e.preventDefault(); selectUser(user); }}
                          >
                            <span className="font-medium">{user.display_name}</span>
                            <span className="ml-2 text-xs text-muted-foreground">{user.email}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          )}
          {!disabledReason && (
            <p className="text-xs text-muted-foreground">
              Người được thêm cần có tài khoản giảng viên đang hoạt động.
            </p>
          )}
        </div>
      </CardContent>

      <ConfirmDialog
        open={confirm !== null}
        title={confirmTitle}
        description={confirmDesc}
        confirmLabel={confirm?.kind === "add" ? "Thêm giảng viên" : "Gỡ giảng viên"}
        destructive={confirm?.kind === "remove"}
        pending={assign.isPending}
        onConfirm={runConfirm}
        onCancel={() => setConfirm(null)}
      />
    </Card>
  );
}
