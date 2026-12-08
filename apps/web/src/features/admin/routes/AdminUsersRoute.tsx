import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageSkeleton } from "@/components/feedback/PageSkeleton";
import { PageHeader } from "@/components/layout/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAdminCreateUser, useAdminUsers } from "@/features/admin/hooks";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import type { AccountStatus, AdminUsersListParams, Role } from "@/lib/api/identity/admin";

function statusLabel(status: AccountStatus): string {
  if (status === "ACTIVE") return "Đang hoạt động";
  if (status === "SUSPENDED") return "Bị tạm khóa";
  return "Chờ kích hoạt";
}

function statusVariant(status: AccountStatus): "default" | "secondary" | "destructive" | "outline" {
  if (status === "ACTIVE") return "default";
  if (status === "SUSPENDED") return "destructive";
  return "secondary";
}

function roleLabel(role: string): string {
  if (role === "SYSTEM_ADMIN") return "Quản trị viên";
  if (role === "TEACHER") return "Giảng viên";
  return "Sinh viên";
}

function CreateUserDialog({ onClose }: { onClose: () => void }) {
  const [email, setEmail] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [role, setRole] = useState<Role>("STUDENT");
  const createUser = useAdminCreateUser();

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    createUser.mutate(
      {
        email,
        first_name: firstName,
        last_name: lastName,
        roles: [role],
        send_activation_email: true,
      },
      { onSuccess: onClose },
    );
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Tạo người dùng mới</DialogTitle>
        </DialogHeader>
        <form id="create-user-form" onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="cu-email">Email</Label>
            <Input
              id="cu-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="user@example.com"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="cu-last">Họ</Label>
              <Input
                id="cu-last"
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                placeholder="Nguyễn"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="cu-first">Tên</Label>
              <Input
                id="cu-first"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                placeholder="Văn A"
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="cu-role">Vai trò</Label>
            <Select value={role} onValueChange={(v) => setRole(v as Role)}>
              <SelectTrigger id="cu-role">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="STUDENT">Sinh viên</SelectItem>
                <SelectItem value="TEACHER">Giảng viên</SelectItem>
                <SelectItem value="SYSTEM_ADMIN">Quản trị viên</SelectItem>
              </SelectContent>
            </Select>
          </div>
          {createUser.isError && (
            <p className="text-sm text-destructive">
              Không tạo được người dùng. Vui lòng kiểm tra lại thông tin.
            </p>
          )}
        </form>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            Hủy
          </Button>
          <Button
            type="submit"
            form="create-user-form"
            disabled={createUser.isPending}
          >
            Tạo tài khoản
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function Component() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [showCreate, setShowCreate] = useState(false);

  const page = Number(searchParams.get("page") ?? "1");
  const params: AdminUsersListParams = {
    search: searchParams.get("search") ?? undefined,
    role: (searchParams.get("role") as Role) || undefined,
    status: (searchParams.get("status") as AccountStatus) || undefined,
    deleted: (searchParams.get("deleted") as AdminUsersListParams["deleted"]) || "active",
    page,
    limit: 20,
  };

  const { data, isLoading, isError, error, refetch } = useAdminUsers(params);

  function setParam(key: string, value: string, empty?: string) {
    const next = new URLSearchParams(searchParams);
    if (!value || value === empty) next.delete(key);
    else next.set(key, value);
    next.delete("page");
    setSearchParams(next);
  }

  function goPage(p: number) {
    const next = new URLSearchParams(searchParams);
    next.set("page", String(p));
    setSearchParams(next);
  }

  if (isLoading) return <PageSkeleton label="Đang tải danh sách người dùng" />;
  if (isError) {
    return (
      <div className="p-6">
        <ErrorState error={error} onRetry={() => void refetch()} />
      </div>
    );
  }

  const users = data?.users ?? [];
  const meta = data?.meta;

  return (
    <div className="space-y-6 p-4 md:p-6">
      <PageHeader title="Quản lý người dùng">
        <Button size="sm" onClick={() => setShowCreate(true)}>
          Tạo người dùng
        </Button>
      </PageHeader>

      {/* Filters */}
      <div className="flex flex-wrap gap-2">
        <Input
          className="h-8 w-48"
          placeholder="Tìm theo tên, email…"
          value={searchParams.get("search") ?? ""}
          onChange={(e) => setParam("search", e.target.value)}
        />
        <Select
          value={searchParams.get("role") ?? "all"}
          onValueChange={(v) => setParam("role", v, "all")}
        >
          <SelectTrigger className="h-8 w-36" aria-label="Lọc theo vai trò">
            <SelectValue placeholder="Vai trò" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Tất cả vai trò</SelectItem>
            <SelectItem value="STUDENT">Sinh viên</SelectItem>
            <SelectItem value="TEACHER">Giảng viên</SelectItem>
            <SelectItem value="SYSTEM_ADMIN">Quản trị viên</SelectItem>
          </SelectContent>
        </Select>
        <Select
          value={searchParams.get("status") ?? "all"}
          onValueChange={(v) => setParam("status", v, "all")}
        >
          <SelectTrigger className="h-8 w-40" aria-label="Lọc theo trạng thái">
            <SelectValue placeholder="Trạng thái" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Tất cả trạng thái</SelectItem>
            <SelectItem value="ACTIVE">Đang hoạt động</SelectItem>
            <SelectItem value="SUSPENDED">Bị tạm khóa</SelectItem>
            <SelectItem value="PENDING_ACTIVATION">Chờ kích hoạt</SelectItem>
          </SelectContent>
        </Select>
        <Select
          value={searchParams.get("deleted") ?? "active"}
          onValueChange={(v) => setParam("deleted", v, "active")}
        >
          <SelectTrigger className="h-8 w-32" aria-label="Lọc theo tình trạng xóa">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="active">Chưa xóa</SelectItem>
            <SelectItem value="deleted">Đã xóa</SelectItem>
            <SelectItem value="all">Tất cả</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* Table */}
      {users.length === 0 ? (
        <EmptyState title="Không có người dùng nào" description="Thử thay đổi bộ lọc." />
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <table className="w-full text-sm">
            <thead className="border-b bg-muted/50">
              <tr>
                <th className="px-4 py-2 text-left font-medium">Người dùng</th>
                <th className="px-4 py-2 text-left font-medium">Vai trò</th>
                <th className="px-4 py-2 text-left font-medium">Trạng thái</th>
                <th className="px-4 py-2 text-left font-medium">Đăng nhập gần nhất</th>
                <th className="px-4 py-2 text-left font-medium">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-muted/30">
                  <td className="px-4 py-3">
                    <div className="font-medium">{u.display_name}</div>
                    <div className="text-xs text-muted-foreground">{u.email}</div>
                    {u.student_id ? (
                      <div className="text-xs text-muted-foreground">MSSV: {u.student_id}</div>
                    ) : null}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {u.roles.map((r) => (
                        <Badge key={r} variant="outline" className="text-xs">
                          {roleLabel(r)}
                        </Badge>
                      ))}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <Badge variant={statusVariant(u.account_status)}>
                      {statusLabel(u.account_status)}
                    </Badge>
                    {u.deleted_at ? (
                      <div className="mt-0.5 text-xs text-muted-foreground">Đã xóa</div>
                    ) : null}
                  </td>
                  <td className="px-4 py-3 text-muted-foreground">
                    {u.last_login_at
                      ? new Date(u.last_login_at).toLocaleDateString("vi-VN")
                      : "Chưa đăng nhập"}
                  </td>
                  <td className="px-4 py-3">
                    <Button asChild variant="ghost" size="sm">
                      <Link to={`/admin/users/${u.id}`}>Chi tiết</Link>
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {meta && meta.total_pages > 1 ? (
        <div className="flex items-center justify-between text-sm text-muted-foreground">
          <span>
            Trang {meta.page}/{meta.total_pages} · {meta.total} người dùng
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={meta.page <= 1}
              onClick={() => goPage(meta.page - 1)}
            >
              Trước
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={meta.page >= meta.total_pages}
              onClick={() => goPage(meta.page + 1)}
            >
              Tiếp
            </Button>
          </div>
        </div>
      ) : null}

      {showCreate ? <CreateUserDialog onClose={() => setShowCreate(false)} /> : null}
    </div>
  );
}
