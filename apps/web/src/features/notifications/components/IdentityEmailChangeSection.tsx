import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { emailChangeErrorMessage } from "@/features/auth/errorMessages";
import { FieldError } from "@/features/notifications/components/FieldError";
import { ApiError } from "@/lib/api/errors";
import type { CurrentUserDto } from "@/lib/api/identity/dto";
import { useConfirmEmailChange, useRequestEmailChange } from "@/lib/query/identityHooks";

function ConfirmEmailChange({ pendingEmail, onDone }: { pendingEmail: string; onDone: () => void }) {
  const confirm = useConfirmEmailChange();
  const [token, setToken] = useState("");
  const error = confirm.error instanceof ApiError ? confirm.error : null;

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    confirm.mutate(token.trim(), {
      onSuccess: (user) => {
        toast.success(`Đã đổi email thành ${user.email}`);
        onDone();
      },
    });
  }

  return (
    <form className="max-w-md space-y-3" onSubmit={handleSubmit}>
      <p className="text-sm text-muted-foreground" role="status">
        Đã gửi hướng dẫn xác minh tới {pendingEmail}. Nhập mã xác minh trong email để hoàn tất.
      </p>
      <div className="space-y-1.5">
        <Label htmlFor="email-change-token">Mã xác minh</Label>
        <Input
          id="email-change-token"
          autoComplete="off"
          value={token}
          onChange={(event) => setToken(event.target.value)}
          aria-invalid={error ? true : undefined}
        />
        {error ? (
          <p className="text-xs text-destructive" role="alert">
            {emailChangeErrorMessage(error)}
          </p>
        ) : null}
      </div>
      <div className="flex gap-2">
        <Button type="submit" disabled={token.trim().length < 16 || confirm.isPending}>
          Xác nhận đổi email
        </Button>
        <Button type="button" variant="outline" onClick={onDone} disabled={confirm.isPending}>
          Hủy
        </Button>
      </div>
    </form>
  );
}

/** Đổi email gồm hai bước: gửi yêu cầu (cần mật khẩu hiện tại nếu tài khoản có mật khẩu), rồi nhập mã xác minh. */
export function IdentityEmailChangeSection({ user }: { user: CurrentUserDto }) {
  const request = useRequestEmailChange();
  const [newEmail, setNewEmail] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [pendingEmail, setPendingEmail] = useState<string | null>(null);
  const error = request.error instanceof ApiError ? request.error : null;
  const fieldErrors = error?.fieldErrors ?? {};
  const generalError = error && Object.keys(fieldErrors).length === 0 ? emailChangeErrorMessage(error) : null;

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    request.mutate(
      {
        new_email: newEmail.trim(),
        ...(user.has_usable_password ? { current_password: currentPassword } : {}),
      },
      {
        onSuccess: (data) => {
          setPendingEmail(data.new_email);
          setNewEmail("");
          setCurrentPassword("");
        },
      },
    );
  }

  return (
    <section aria-labelledby="email-change-title" className="space-y-4">
      <header className="space-y-1">
        <h2 id="email-change-title" className="text-lg font-semibold">
          Đổi email
        </h2>
        <p className="text-sm text-muted-foreground">
          Email mới chỉ có hiệu lực sau khi bạn xác minh bằng mã gửi tới địa chỉ đó.
        </p>
      </header>
      {pendingEmail ? (
        <ConfirmEmailChange pendingEmail={pendingEmail} onDone={() => setPendingEmail(null)} />
      ) : (
        <form className="max-w-md space-y-4" onSubmit={handleSubmit}>
          <div className="space-y-1.5">
            <Label htmlFor="email-change-new">Email mới</Label>
            <Input
              id="email-change-new"
              type="email"
              autoComplete="email"
              value={newEmail}
              onChange={(event) => setNewEmail(event.target.value)}
              aria-invalid={fieldErrors.new_email ? true : undefined}
            />
            <FieldError messages={fieldErrors.new_email} />
          </div>
          {user.has_usable_password ? (
            <div className="space-y-1.5">
              <Label htmlFor="email-change-password">Mật khẩu hiện tại</Label>
              <Input
                id="email-change-password"
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
              />
            </div>
          ) : null}
          {generalError ? (
            <p className="text-sm text-destructive" role="alert">
              {generalError}
            </p>
          ) : null}
          <Button
            type="submit"
            disabled={!newEmail.trim() || (user.has_usable_password && !currentPassword) || request.isPending}
          >
            Gửi yêu cầu đổi email
          </Button>
        </form>
      )}
    </section>
  );
}
