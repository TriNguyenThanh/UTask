import { isSafeInternalPath } from "@/lib/navigation/safeInternalPath";

/**
 * Đường dẫn Google chuyển người dùng về sau khi đồng ý. Backend chỉ chấp nhận đúng giá trị này
 * (`IDENTITY_GOOGLE_CALLBACK_URI`), nên cấu hình backend và Google Cloud Console phải trùng với nó.
 */
export const GOOGLE_CALLBACK_PATH = "/auth/google/callback";

const RETURN_TO_KEY = "utask.googleReturnTo";

export function googleRedirectUri(): string {
  return `${window.location.origin}${GOOGLE_CALLBACK_PATH}`;
}

/** Trình duyệt rời trang để sang Google nên phải nhớ trang đích trong `sessionStorage`. */
export function rememberGoogleReturnTo(returnTo: unknown): void {
  if (isSafeInternalPath(returnTo)) {
    sessionStorage.setItem(RETURN_TO_KEY, returnTo);
  } else {
    sessionStorage.removeItem(RETURN_TO_KEY);
  }
}

/** Đọc rồi xóa trang đích đã nhớ; trả state tương thích `resolveLoginTarget`. */
export function takeGoogleReturnTo(): { returnTo: string } | null {
  const stored = sessionStorage.getItem(RETURN_TO_KEY);
  sessionStorage.removeItem(RETURN_TO_KEY);
  return isSafeInternalPath(stored) ? { returnTo: stored } : null;
}
