import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { KeyRound, Link2, TriangleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/features/auth/AuthProvider";
import { deleteAccountErrorMessage, unlinkGoogleErrorMessage } from "@/features/auth/errorMessages";
import { FieldError } from "@/features/notifications/components/FieldError";
import { ApiError } from "@/lib/api/errors";
import { useDeleteAccount, useSetPassword, useUnlinkGoogle } from "@/lib/query/identityHooks";

export const PASSWORD_SET_NOTICE = "Đã đặt mật khẩu. Hãy đăng nhập lại bằng mật khẩu mới.";
export const ACCOUNT_DELETED_NOTICE = "Tài khoản của bạn đã được vô hiệu hóa.";

/** Dành cho tài khoản chỉ đăng nhập bằng Google và chưa có mật khẩu; thay cho form đổi mật khẩu. */
export function PasswordSetSection() {
  const auth = useAuth();
  const navigate = useNavigate();
  const setPassword = useSetPassword();
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const mismatch = confirmPassword.length > 0 && confirmPassword !== newPassword;
  const error = setPassword.error instanceof ApiError ? setPassword.error : null;
  const fieldErrors = error?.fieldErrors ?? {};
  const hasFieldErrors = Object.keys(fieldErrors).length > 0;

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mismatch || setPassword.isPending) {
      return;
    }
    setPassword.mutate(
      { new_password1: newPassword, new_password2: confirmPassword },
      {
        onSuccess: () => {
          // Backend thu hồi mọi phiên khi đặt mật khẩu, kể cả phiên này.
          auth.handleUnauthorized();
          navigate("/login", { replace: true, state: { notice: PASSWORD_SET_NOTICE } });
        },
      },
    );
  }

  return (
    <section aria-labelledby="password-set-section-title" className="space-y-4">
      <header className="space-y-1">
        <h2 id="password-set-section-title" className="flex items-center gap-2 text-lg font-semibold">
          <KeyRound className="size-5 text-primary" aria-hidden />
          Đặt mật khẩu
        </h2>
        <p className="text-sm text-muted-foreground">
          Tài khoản của bạn đang đăng nhập bằng Google và chưa có mật khẩu. Đặt mật khẩu để có thể đăng nhập bằng email,
          hoặc hủy liên kết Google. Đặt mật khẩu sẽ đăng xuất mọi thiết bị, kể cả thiết bị này.
        </p>
      </header>
      <form className="max-w-md space-y-4 short:space-y-3" onSubmit={handleSubmit}>
        <div className="space-y-1.5">
          <Label htmlFor="security-set-password">Mật khẩu mới</Label>
          <Input
            id="security-set-password"
            type="password"
            autoComplete="new-password"
            value={newPassword}
            onChange={(event) => setNewPassword(event.target.value)}
            aria-invalid={fieldErrors.new_password1 ? true : undefined}
          />
          <FieldError messages={fieldErrors.new_password1} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="security-set-password-confirm">Xác nhận mật khẩu mới</Label>
          <Input
            id="security-set-password-confirm"
            type="password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
            aria-invalid={mismatch || fieldErrors.new_password2 ? true : undefined}
          />
          {mismatch ? (
            <p className="text-xs text-destructive" role="alert">
              Xác nhận mật khẩu không khớp.
            </p>
          ) : null}
          <FieldError messages={fieldErrors.new_password2} />
        </div>
        {error && !hasFieldErrors ? (
          <p className="text-sm text-destructive" role="alert">
            {error.message}
          </p>
        ) : null}
        <Button type="submit" disabled={mismatch || !newPassword || !confirmPassword || setPassword.isPending}>
          Đặt mật khẩu
        </Button>
      </form>
    </section>
  );
}

/** Chỉ hiện khi tài khoản đã liên kết Google. Chưa có mật khẩu thì không cho hủy để khỏi mất đường đăng nhập. */
export function LinkedProvidersSection() {
  const auth = useAuth();
  const unlinkGoogle = useUnlinkGoogle();
  const user = auth.user;

  if (!user?.linked_providers.includes("google")) {
    return null;
  }

  function handleUnlink() {
    unlinkGoogle.mutate(undefined, {
      onSuccess: () => toast.success("Đã hủy liên kết Google."),
      onError: (error) =>
        toast.error(error instanceof ApiError ? unlinkGoogleErrorMessage(error) : "Không thể hủy liên kết Google."),
    });
  }

  return (
    <section aria-labelledby="linked-providers-title" className="space-y-4">
      <header className="space-y-1">
        <h2 id="linked-providers-title" className="flex items-center gap-2 text-lg font-semibold">
          <Link2 className="size-5 text-primary" aria-hidden />
          Tài khoản liên kết
        </h2>
        <p className="text-sm text-muted-foreground">Các cách đăng nhập bên ngoài đang gắn với tài khoản này.</p>
      </header>
      <div className="flex flex-col gap-2 rounded-lg border px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-sm font-medium">Google</p>
          {user.has_usable_password ? null : (
            <p className="text-xs text-muted-foreground">Hãy đặt mật khẩu trước khi hủy liên kết Google.</p>
          )}
        </div>
        <Button
          size="sm"
          variant="outline"
          onClick={handleUnlink}
          disabled={!user.has_usable_password || unlinkGoogle.isPending}
        >
          Hủy liên kết Google
        </Button>
      </div>
    </section>
  );
}

function DeleteAccountDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const auth = useAuth();
  const navigate = useNavigate();
  const deleteAccount = useDeleteAccount();
  const [currentPassword, setCurrentPassword] = useState("");
  const [reason, setReason] = useState("");
  const needsPassword = auth.user?.has_usable_password ?? true;
  const error = deleteAccount.error instanceof ApiError ? deleteAccount.error : null;

  function confirm() {
    deleteAccount.mutate(
      {
        ...(needsPassword ? { current_password: currentPassword } : {}),
        ...(reason.trim() ? { reason: reason.trim() } : {}),
      },
      {
        onSuccess: () => {
          auth.handleUnauthorized();
          navigate("/login", { replace: true, state: { notice: ACCOUNT_DELETED_NOTICE } });
        },
      },
    );
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !deleteAccount.isPending && onOpenChange(next)}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Vô hiệu hóa tài khoản?</DialogTitle>
          <DialogDescription>
            Bạn sẽ bị đăng xuất khỏi mọi thiết bị và không thể đăng nhập lại bằng tài khoản này.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {needsPassword ? (
            <div className="space-y-1.5">
              <Label htmlFor="delete-account-password">Mật khẩu hiện tại</Label>
              <Input
                id="delete-account-password"
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
              />
            </div>
          ) : null}
          <div className="space-y-1.5">
            <Label htmlFor="delete-account-reason">Lý do (không bắt buộc)</Label>
            <Textarea
              id="delete-account-reason"
              maxLength={500}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </div>
          {error ? (
            <p className="text-sm text-destructive" role="alert">
              {deleteAccountErrorMessage(error)}
            </p>
          ) : null}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={deleteAccount.isPending}>
            Hủy
          </Button>
          <Button
            variant="destructive"
            onClick={confirm}
            disabled={deleteAccount.isPending || (needsPassword && !currentPassword)}
          >
            Vô hiệu hóa tài khoản
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function DeleteAccountSection() {
  const [confirming, setConfirming] = useState(false);

  return (
    <section aria-labelledby="delete-account-title" className="space-y-4">
      <h2 id="delete-account-title" className="flex items-center gap-2 text-lg font-semibold text-destructive">
        <TriangleAlert className="size-5" aria-hidden />
        Vô hiệu hóa tài khoản
      </h2>
      <p className="text-sm text-muted-foreground">
        Tài khoản sẽ bị khóa và mọi phiên đăng nhập bị thu hồi. Bạn không thể tự mở lại tài khoản.
      </p>
      <Button variant="outline" className="text-destructive" onClick={() => setConfirming(true)}>
        Vô hiệu hóa tài khoản
      </Button>
      {confirming ? <DeleteAccountDialog open onOpenChange={setConfirming} /> : null}
    </section>
  );
}
