import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ErrorState } from "@/components/feedback/ErrorState";
import { PageSkeleton } from "@/components/feedback/PageSkeleton";
import { ConfirmDialog } from "@/components/feedback/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  useAdminUser,
  useAdminUserSessions,
  useAddAdminUserRole,
  useRemoveAdminUserRole,
  useChangeAdminUserStatus,
  useUnlockAdminUserLogin,
  useRevokeAdminUserSession,
  useRevokeAllAdminUserSessions,
  useSoftDeleteAdminUser,
} from "@/features/admin/hooks";
import type { Role } from "@/lib/api/identity/admin";

function roleLabel(r: string): string {
  if (r === "SYSTEM_ADMIN") return "Quản trị viên";
  if (r === "TEACHER") return "Giảng viên";
  return "Sinh viên";
}

function statusLabel(s: string): string {
  if (s === "ACTIVE") return "Đang hoạt động";
  if (s === "SUSPENDED") return "Bị tạm khóa";
  return "Chờ kích hoạt";
}

const ALL_ROLES: Role[] = ["STUDENT", "TEACHER", "SYSTEM_ADMIN"];

export function Component() {
  const { userId = "" } = useParams<{ userId: string }>();
  const { data: user, isLoading, isError, error, refetch } = useAdminUser(userId);

  const [includeRevoked, setIncludeRevoked] = useState(false);
  const { data: sessions = [] } = useAdminUserSessions(userId, includeRevoked);

  const addRole = useAddAdminUserRole(userId);
  const removeRole = useRemoveAdminUserRole(userId);
  const changeStatus = useChangeAdminUserStatus(userId);
  const unlockLogin = useUnlockAdminUserLogin(userId);
  const revokeSession = useRevokeAdminUserSession(userId);
  const revokeAll = useRevokeAllAdminUserSessions(userId);
  const softDelete = useSoftDeleteAdminUser(userId);

  const [roleToAdd, setRoleToAdd] = useState<Role>("STUDENT");
  const [confirm, setConfirm] = useState<null | {
    title: string;
    description: string;
    confirmLabel: string;
    destructive?: boolean;
    onConfirm: () => void;
  }>(null);

  if (isLoading) return <PageSkeleton label="Đang tải thông tin người dùng" />;
  if (isError) {
    return (
      <div className="p-6">
        <ErrorState error={error} onRetry={() => void refetch()} />
      </div>
    );
  }
  if (!user) return null;

  function ask(
    title: string,
    description: string,
    confirmLabel: string,
    onConfirm: () => void,
    destructive = false,
  ) {
    setConfirm({ title, description, confirmLabel, onConfirm, destructive });
  }

  return (
    <div className="space-y-6 p-4 md:p-6 max-w-3xl">
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <Link to="/admin/users" className="hover:underline">
          Quản lý người dùng
        </Link>
        <span>/</span>
        <span>{user.display_name}</span>
      </div>

      {/* Basic info */}
      <section className="rounded-lg border p-4 space-y-3">
        <h2 className="font-semibold">Thông tin tài khoản</h2>
        <div className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
          <div>
            <span className="text-muted-foreground">Tên hiển thị: </span>
            {user.display_name}
          </div>
          <div>
            <span className="text-muted-foreground">Email: </span>
            {user.email}
          </div>
          <div>
            <span className="text-muted-foreground">Tên đăng nhập: </span>
            {user.username}
          </div>
          <div>
            <span className="text-muted-foreground">MSSV: </span>
            {user.student_id ?? "—"}
          </div>
          <div>
            <span className="text-muted-foreground">Trạng thái: </span>
            <Badge variant={user.account_status === "ACTIVE" ? "default" : "destructive"}>
              {statusLabel(user.account_status)}
            </Badge>
          </div>
          <div>
            <span className="text-muted-foreground">Email xác minh: </span>
            {user.is_email_verified ? "Đã xác minh" : "Chưa xác minh"}
          </div>
          <div>
            <span className="text-muted-foreground">Đăng nhập gần nhất: </span>
            {user.last_login_at
              ? new Date(user.last_login_at).toLocaleString("vi-VN")
              : "Chưa đăng nhập"}
          </div>
          <div>
            <span className="text-muted-foreground">Phiên đang hoạt động: </span>
            {user.active_sessions_count}
          </div>
          {user.is_login_locked ? (
            <div className="col-span-2 text-destructive text-xs">
              Đang bị khóa đăng nhập ({user.failed_login_attempts} lần sai)
              {user.locked_until ? ` đến ${new Date(user.locked_until).toLocaleString("vi-VN")}` : ""}
            </div>
          ) : null}
          {user.deleted_at ? (
            <div className="col-span-2 text-destructive text-xs">
              Đã xóa lúc {new Date(user.deleted_at).toLocaleString("vi-VN")}
            </div>
          ) : null}
        </div>

        <div className="flex flex-wrap gap-2 pt-2 border-t">
          {user.account_status !== "SUSPENDED" ? (
            <Button
              size="sm"
              variant="destructive"
              disabled={changeStatus.isPending}
              onClick={() =>
                ask(
                  "Tạm khóa tài khoản",
                  `Tài khoản ${user.display_name} sẽ bị tạm khóa và không thể đăng nhập.`,
                  "Tạm khóa",
                  () => changeStatus.mutate({ status: "SUSPENDED" }),
                  true,
                )
              }
            >
              Tạm khóa
            </Button>
          ) : (
            <Button
              size="sm"
              disabled={changeStatus.isPending}
              onClick={() =>
                ask(
                  "Kích hoạt lại tài khoản",
                  `Tài khoản ${user.display_name} sẽ được kích hoạt trở lại.`,
                  "Kích hoạt",
                  () => changeStatus.mutate({ status: "ACTIVE" }),
                )
              }
            >
              Kích hoạt lại
            </Button>
          )}

          {user.is_login_locked ? (
            <Button
              size="sm"
              variant="outline"
              disabled={unlockLogin.isPending}
              onClick={() =>
                ask(
                  "Mở khóa đăng nhập",
                  `Xóa ghi nhận đăng nhập sai của ${user.display_name}.`,
                  "Mở khóa",
                  () => unlockLogin.mutate(),
                )
              }
            >
              Mở khóa đăng nhập
            </Button>
          ) : null}

          {!user.deleted_at ? (
            <Button
              size="sm"
              variant="destructive"
              disabled={softDelete.isPending}
              onClick={() =>
                ask(
                  "Xóa tài khoản",
                  `Tài khoản ${user.display_name} sẽ bị xóa mềm. Có thể khôi phục sau.`,
                  "Xóa",
                  () => softDelete.mutate(),
                  true,
                )
              }
            >
              Xóa tài khoản
            </Button>
          ) : null}

          <Button asChild variant="ghost" size="sm">
            <Link
              to={`/admin/audit-logs?target_user_id=${user.id}`}
            >
              Xem nhật ký
            </Link>
          </Button>
        </div>
      </section>

      {/* Roles */}
      <section className="rounded-lg border p-4 space-y-3">
        <h2 className="font-semibold">Vai trò</h2>
        <div className="flex flex-wrap gap-2">
          {user.roles.map((r) => (
            <div key={r} className="flex items-center gap-1">
              <Badge variant="outline">{roleLabel(r)}</Badge>
              {user.roles.length > 1 ? (
                <Button
                  size="sm"
                  variant="ghost"
                  className="h-5 w-5 p-0 text-muted-foreground hover:text-destructive"
                  disabled={removeRole.isPending}
                  aria-label={`Gỡ vai trò ${roleLabel(r)}`}
                  onClick={() =>
                    ask(
                      "Gỡ vai trò",
                      `Gỡ vai trò ${roleLabel(r)} khỏi tài khoản ${user.display_name}?`,
                      "Gỡ",
                      () => removeRole.mutate(r as Role),
                      true,
                    )
                  }
                >
                  ×
                </Button>
              ) : null}
            </div>
          ))}
        </div>
        <div className="flex items-center gap-2 pt-1">
          {(() => {
            const available = ALL_ROLES.filter((r) => !user.roles.includes(r));
            const effectiveRole = available.includes(roleToAdd) ? roleToAdd : (available[0] ?? roleToAdd);
            return (
              <>
                <Select value={effectiveRole} onValueChange={(v) => setRoleToAdd(v as Role)}>
                  <SelectTrigger className="h-8 w-40" aria-label="Vai trò cần thêm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {available.map((r) => (
                      <SelectItem key={r} value={r}>
                        {roleLabel(r)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Button
                  size="sm"
                  disabled={addRole.isPending || available.length === 0}
                  onClick={() =>
                    ask(
                      "Thêm vai trò",
                      `Thêm vai trò ${roleLabel(effectiveRole)} cho ${user.display_name}?`,
                      "Thêm",
                      () => addRole.mutate(effectiveRole),
                    )
                  }
                >
                  Thêm vai trò
                </Button>
              </>
            );
          })()}
        </div>
      </section>

      {/* Sessions */}
      <section className="rounded-lg border p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Phiên đăng nhập</h2>
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2 text-sm">
              <Checkbox
                id="include-revoked"
                checked={includeRevoked}
                onCheckedChange={(c) => setIncludeRevoked(Boolean(c))}
              />
              <Label htmlFor="include-revoked">Gồm phiên đã thu hồi</Label>
            </div>
            <Button
              size="sm"
              variant="destructive"
              disabled={revokeAll.isPending || sessions.filter((s) => !s.is_revoked).length === 0}
              onClick={() =>
                ask(
                  "Thu hồi tất cả phiên",
                  `Mọi phiên đang hoạt động của ${user.display_name} sẽ bị đăng xuất.`,
                  "Thu hồi tất cả",
                  () => revokeAll.mutate(),
                  true,
                )
              }
            >
              Thu hồi tất cả
            </Button>
          </div>
        </div>

        {sessions.length === 0 ? (
          <p className="text-sm text-muted-foreground">Không có phiên nào.</p>
        ) : (
          <div className="space-y-2">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between rounded-md border px-3 py-2 text-sm"
              >
                <div>
                  <div className="font-medium">{s.device_name || "Thiết bị không rõ"}</div>
                  <div className="text-xs text-muted-foreground">
                    {s.ip_address} · {new Date(s.created_at).toLocaleString("vi-VN")}
                  </div>
                  {s.is_revoked ? (
                    <Badge variant="secondary" className="mt-0.5 text-xs">
                      Đã thu hồi
                    </Badge>
                  ) : null}
                </div>
                {!s.is_revoked ? (
                  <Button
                    size="sm"
                    variant="destructive"
                    disabled={revokeSession.isPending}
                    onClick={() =>
                      ask(
                        "Thu hồi phiên",
                        "Phiên đăng nhập này sẽ bị kết thúc ngay lập tức.",
                        "Thu hồi",
                        () => revokeSession.mutate(s.id),
                        true,
                      )
                    }
                  >
                    Thu hồi
                  </Button>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Confirm dialog */}
      {confirm ? (
        <ConfirmDialog
          open
          title={confirm.title}
          description={confirm.description}
          confirmLabel={confirm.confirmLabel}
          destructive={confirm.destructive}
          pending={
            changeStatus.isPending ||
            unlockLogin.isPending ||
            softDelete.isPending ||
            addRole.isPending ||
            removeRole.isPending ||
            revokeSession.isPending ||
            revokeAll.isPending
          }
          onConfirm={() => {
            confirm.onConfirm();
            setConfirm(null);
          }}
          onCancel={() => setConfirm(null)}
        />
      ) : null}
    </div>
  );
}
