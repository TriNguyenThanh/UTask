const CSRF_COOKIE = "csrftoken";
/** `GET /api/auth/csrf` đặt cookie `csrftoken` (JS đọc được) và trả `Cache-Control: no-store`. */
const WARMUP_PATH = "/api/auth/csrf";

function readCsrfCookie(): string | null {
  const entry = document.cookie.split("; ").find((item) => item.startsWith(`${CSRF_COOKIE}=`));
  return entry ? decodeURIComponent(entry.slice(CSRF_COOKIE.length + 1)) : null;
}

/** Trả token CSRF; `null` nếu backend không cấp (khi đó backend tự quyết định chấp nhận hay 403). */
export async function ensureCsrfToken(baseUrl: string): Promise<string | null> {
  const existing = readCsrfCookie();
  if (existing) {
    return existing;
  }
  try {
    await fetch(`${baseUrl.replace(/\/$/, "")}${WARMUP_PATH}`, { credentials: "include" });
  } catch {
    return null;
  }
  return readCsrfCookie();
}
