import { useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { avatarErrorMessage } from "@/features/auth/errorMessages";
import { initialsOf } from "@/features/notifications/components/SettingsProfilePage";
import { ApiError } from "@/lib/api/errors";
import type { CurrentUserDto } from "@/lib/api/identity/dto";
import { useDeleteAvatar, useUploadAvatar } from "@/lib/query/identityHooks";

const ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 5 * 1024 * 1024;

function validateImage(file: File): string | null {
  if (!ACCEPTED_TYPES.includes(file.type)) {
    return "Chỉ hỗ trợ ảnh JPEG, PNG hoặc WebP.";
  }
  if (file.size > MAX_BYTES) {
    return "Ảnh không được vượt quá 5 MB.";
  }
  return null;
}

/** Ảnh đại diện: tải lên qua backend (xin chỗ tải, tải thẳng lên kho lưu trữ, xác nhận) hoặc xóa. */
export function IdentityAvatarField({ user }: { user: CurrentUserDto }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const upload = useUploadAvatar(user);
  const remove = useDeleteAvatar(user);
  const [error, setError] = useState<string | null>(null);
  const busy = upload.isPending || remove.isPending;
  const name = user.display_name || `${user.last_name} ${user.first_name}`;

  function fail(cause: unknown) {
    setError(cause instanceof ApiError ? avatarErrorMessage(cause) : "Không thể cập nhật ảnh đại diện. Hãy thử lại.");
  }

  function handleFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    // Cho phép chọn lại đúng tệp vừa chọn.
    event.target.value = "";
    if (!file) {
      return;
    }
    const problem = validateImage(file);
    if (problem) {
      setError(problem);
      return;
    }
    setError(null);
    upload.mutate(file, { onSuccess: () => toast.success("Đã cập nhật ảnh đại diện"), onError: fail });
  }

  function handleRemove() {
    setError(null);
    remove.mutate(undefined, { onSuccess: () => toast.success("Đã xóa ảnh đại diện"), onError: fail });
  }

  return (
    <div className="flex flex-col items-start gap-5 border-y py-4 short:py-2 sm:flex-row sm:items-center">
      {user.avatar_url ? (
        <img
          src={user.avatar_url}
          alt={`Ảnh đại diện của ${name}`}
          className="size-16 short:size-10 shrink-0 rounded-full object-cover"
        />
      ) : (
        <div
          className="flex size-16 short:size-10 shrink-0 items-center justify-center rounded-full bg-secondary text-xl font-bold text-primary"
          aria-hidden
        >
          {initialsOf(name)}
        </div>
      )}
      <div className="flex-1 space-y-2">
        <p className="text-sm text-muted-foreground">
          Ảnh JPEG, PNG hoặc WebP, tối đa 5 MB. Chưa có ảnh thì hiển thị chữ cái đầu họ và tên.
        </p>
        <div className="flex flex-wrap gap-2">
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED_TYPES.join(",")}
            className="sr-only"
            aria-label="Chọn ảnh đại diện"
            tabIndex={-1}
            onChange={handleFile}
          />
          <Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => inputRef.current?.click()}>
            {upload.isPending ? "Đang tải ảnh" : "Tải ảnh lên"}
          </Button>
          {user.avatar_url ? (
            <Button type="button" variant="outline" size="sm" disabled={busy} onClick={handleRemove}>
              Xóa ảnh
            </Button>
          ) : null}
        </div>
        {error ? (
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
        ) : null}
      </div>
    </div>
  );
}
