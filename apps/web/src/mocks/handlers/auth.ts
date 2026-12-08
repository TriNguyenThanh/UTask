import { delay, http, HttpResponse, type HttpHandler } from "msw";

import { buildMockAuthUser } from "@/mocks/data/authUsers";
import { resolveMockUserId } from "@/mocks/resolveMockUserId";
import {
  DEMO_PASSWORD,
  MOCK_USERS,
} from "@/mocks/data/database";
import type { MockDatabase } from "@/mocks/data/database";
import type { MockRepository } from "@/mocks/data/storage";
import type { MockScenario } from "@/mocks/scenarios";
import type { AuthUser } from "@/features/auth/types";
import type { SessionDto } from "@/lib/api/identity/dto";

export const SERVER_ERROR = "Lỗi hệ thống, vui lòng thử lại sau.";

function sleepFor(scenario: MockScenario): Promise<void> | undefined {
  return scenario === "slow-network" ? delay(1200) : undefined;
}

function ok<T>(data: T) {
  return HttpResponse.json({ success: true, message: "OK", data, meta: null, error: null });
}

/**
 * Cookie refresh mô phỏng `refresh_token` của backend: `mock-refresh:<userId>:<sessionId>`.
 * Handler MSW chạy trong trang nên đọc/ghi thẳng `document.cookie`; MSW 3 không lưu `Set-Cookie`
 * của phản hồi mock trong môi trường test (Node) và cookie HttpOnly sẽ vô hình với handler.
 */
const REFRESH_COOKIE = "refresh_token";

function setRefreshCookie(value: string, maxAgeSeconds = 7 * 24 * 3600) {
  document.cookie = `${REFRESH_COOKIE}=${value}; Path=/; Max-Age=${maxAgeSeconds}; SameSite=Lax`;
}

function readRefreshCookie(): string {
  const entry = document.cookie.split("; ").find((item) => item.startsWith(`${REFRESH_COOKIE}=`));
  return entry ? entry.slice(REFRESH_COOKIE.length + 1) : "";
}

function fail(status: number, code: string, message: string, details: { field?: string; issue: string }[] = []) {
  return HttpResponse.json(
    { success: false, message, data: null, meta: null, error: { code, details } },
    { status },
  );
}

/** Link demo: `/auth/activate?key=mock-activation-key`, `/auth/reset?uid=mock&token=mock-reset-token`. */
export const MOCK_ACTIVATION_KEY = "mock-activation-key";
export const MOCK_RESET_TOKEN = "mock-reset-token";
export const MOCK_EMAIL_CHANGE_TOKEN = "mock-email-change-token";
export const MOCK_GOOGLE_CODE = "mock-google-code";
export const MOCK_GOOGLE_STATE = "mock-google-state";
const MOCK_STORAGE_ORIGIN = "https://mock-storage.utask.test";
const AVATAR_EXTENSIONS: Record<string, string> = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp" };

const PROFILE_FIELDS = new Set([
  "student_id",
  "first_name",
  "last_name",
  "phone_number",
  "bio",
  "academic_year",
  "faculty",
  "timezone",
  "preferences",
]);

function userForToken(db: MockDatabase, request: Request): AuthUser | null {
  const userId = resolveMockUserId(request);
  return userId ? db.authUsersById[userId] ?? null : null;
}

/** Token mock có dạng `mock-access:<userId>:<sessionId>`; `<sessionId>` xác định phiên hiện tại. */
function currentSessionId(request: Request): string | null {
  return /^Bearer mock-access:[^:]+:(.+)$/.exec(request.headers.get("Authorization") ?? "")?.[1] ?? null;
}

interface MockSession {
  userId: string;
  dto: Omit<SessionDto, "is_current">;
}

export function createAuthHandlers(
  scenario: MockScenario,
  repository: MockRepository,
): HttpHandler[] {
  const { db } = repository;
  const sessions = new Map<string, MockSession>();
  let sequence = 0;
  let pendingEmailChange: { userId: string; newEmail: string } | null = null;

  function openSession(userId: string, deviceName: string): string {
    sequence += 1;
    const sessionId = `mock-session-${sequence}`;
    const now = new Date();
    sessions.set(sessionId, {
      userId,
      dto: {
        id: sessionId,
        token_family: `mock-family-${sequence}`,
        device_name: deviceName,
        ip_address: "127.0.0.1",
        created_at: now.toISOString(),
        expires_at: new Date(now.getTime() + 7 * 24 * 3600 * 1000).toISOString(),
      },
    });
    setRefreshCookie(`mock-refresh:${userId}:${sessionId}`);
    return `mock-access:${userId}:${sessionId}`;
  }

  function revokeAllSessions(userId: string) {
    for (const [id, session] of sessions) {
      if (session.userId === userId) {
        sessions.delete(id);
      }
    }
    setRefreshCookie("", 0);
  }

  const unauthenticated = () =>
    fail(401, "AUTHENTICATION_REQUIRED", "Yêu cầu thông tin xác thực để thực hiện thao tác.");

  return [
    http.post("/api/auth/register", async ({ request }) => {
      await sleepFor(scenario);
      const body = await request.json() as Record<string, string>;
      const email = (body.email ?? "").trim().toLowerCase();
      if (Object.values(db.authUsersById).some((user) => user.email.toLowerCase() === email)) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "email", issue: "A user is already registered with this e-mail address." }]);
      }
      if (body.password1 !== body.password2) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "password2", issue: "The two password fields didn't match." }]);
      }
      return HttpResponse.json(
        {
          success: true,
          message: "Đăng ký thành công.",
          data: {
            user: buildMockAuthUser({ id: `mock-${email}`, email, display_name: `${body.last_name} ${body.first_name}`, roles: ["STUDENT"] }),
            account_status: "PENDING_ACTIVATION",
          },
          meta: null,
          error: null,
        },
        { status: 201 },
      );
    }),

    http.post("/api/auth/activate", async ({ request }) => {
      await sleepFor(scenario);
      const body = await request.json() as Record<string, string>;
      if (body.key !== MOCK_ACTIVATION_KEY) {
        return fail(404, "RESOURCE_NOT_FOUND", "Invalid or expired activation key.");
      }
      return ok(null);
    }),

    http.post("/api/auth/activation/resend", async () => {
      await sleepFor(scenario);
      return ok({ detail: "If eligible, verification instructions have been queued." });
    }),

    http.post("/api/auth/password-reset/request", async () => {
      await sleepFor(scenario);
      if (scenario === "server-error") {
        return fail(503, "IDENTITY_UNAVAILABLE", "Dịch vụ tạm thời không khả dụng.");
      }
      return ok({ detail: "Password reset e-mail has been sent." });
    }),

    http.post("/api/auth/password-reset/confirm", async ({ request }) => {
      await sleepFor(scenario);
      const body = await request.json() as Record<string, string>;
      if (body.token !== MOCK_RESET_TOKEN) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.", [{ field: "token", issue: "Invalid value" }]);
      }
      if (body.new_password1 !== body.new_password2) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "new_password2", issue: "The two password fields didn't match." }]);
      }
      return ok(null);
    }),

    http.post("/api/auth/login", async ({ request }) => {
      await sleepFor(scenario);
      if (scenario === "server-error") {
        return fail(500, "INTERNAL_ERROR", SERVER_ERROR);
      }
      const body = await request.json() as { email?: string; password?: string; device_name?: string };
      const email = body.email?.trim().toLowerCase();
      const user = MOCK_USERS.find((candidate) => candidate.email === email);
      if (!user || body.password !== DEMO_PASSWORD) {
        return fail(401, "INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng.");
      }
      return ok({ access: openSession(user.id, body.device_name ?? "Trình duyệt web"), refresh: "", user });
    }),

    // Backend đặt cookie `csrftoken` ở endpoint CSRF riêng; MSW không áp `Set-Cookie` nên ghi thẳng vào document.
    http.get("/api/auth/csrf", () => {
      document.cookie = "csrftoken=mock-csrf; Path=/";
      return ok({ csrf_token: "mock-csrf" });
    }),

    http.post("/api/auth/logout", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      const sessionId = currentSessionId(request);
      if (!user || !sessionId || sessions.get(sessionId)?.userId !== user.id) {
        return fail(401, "TOKEN_REVOKED", "Phiên đăng nhập đã bị thu hồi.");
      }
      sessions.delete(sessionId);
      setRefreshCookie("", 0);
      return ok(null);
    }),

    http.post("/api/auth/refresh", async () => {
      await sleepFor(scenario);
      const match = /^mock-refresh:([^:]+):(.+)$/.exec(readRefreshCookie());
      if (!match || !db.authUsersById[match[1]]) {
        return fail(401, "INVALID_TOKEN", "Token không hợp lệ.");
      }
      return ok({
        access: `mock-access:${match[1]}:${match[2]}`,
        access_expiration: new Date(Date.now() + 15 * 60 * 1000).toISOString(),
      });
    }),

    http.post("/api/auth/logout-all", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return fail(401, "AUTHENTICATION_REQUIRED", "Yêu cầu thông tin xác thực để thực hiện thao tác.");
      }
      let revoked = 0;
      for (const [id, session] of sessions) {
        if (session.userId === user.id) {
          sessions.delete(id);
          revoked += 1;
        }
      }
      setRefreshCookie("", 0);
      return ok({ revoked_sessions_count: revoked });
    }),

    http.get("/api/auth/sessions", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return fail(401, "AUTHENTICATION_REQUIRED", "Yêu cầu thông tin xác thực để thực hiện thao tác.");
      }
      const current = currentSessionId(request);
      const items: SessionDto[] = [...sessions.values()]
        .filter((session) => session.userId === user.id)
        .map((session) => ({ ...session.dto, is_current: session.dto.id === current }));
      return ok(items);
    }),

    http.delete("/api/auth/sessions/:sessionId", async ({ request, params }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return fail(401, "AUTHENTICATION_REQUIRED", "Yêu cầu thông tin xác thực để thực hiện thao tác.");
      }
      const sessionId = String(params.sessionId);
      if (sessions.get(sessionId)?.userId !== user.id) {
        return fail(404, "SESSION_NOT_FOUND", "Không tìm thấy phiên đăng nhập.");
      }
      if (sessionId === currentSessionId(request)) {
        setRefreshCookie("", 0);
      }
      sessions.delete(sessionId);
      return ok(null);
    }),

    http.patch("/api/auth/users/me", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return fail(401, "AUTHENTICATION_REQUIRED", "Yêu cầu thông tin xác thực để thực hiện thao tác.");
      }
      const body = await request.json() as Record<string, unknown>;
      const unknown = Object.keys(body).filter((key) => !PROFILE_FIELDS.has(key));
      if (unknown.length > 0) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          unknown.map((field) => ({ field, issue: "Unknown field." })));
      }
      const normalizedStudentId = "student_id" in body
        ? typeof body.student_id === "string"
          ? body.student_id.trim().toUpperCase() || null
          : body.student_id
        : user.student_id;
      if (normalizedStudentId !== null && typeof normalizedStudentId !== "string") {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "student_id", issue: "MSSV không hợp lệ." }]);
      }
      if (
        normalizedStudentId &&
        Object.values(db.authUsersById).some(
          (candidate) => candidate.id !== user.id && candidate.student_id === normalizedStudentId,
        )
      ) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "student_id", issue: "MSSV này đã được gán cho tài khoản khác." }]);
      }
      const updated = { ...user, ...body, student_id: normalizedStudentId };
      updated.display_name = `${updated.last_name} ${updated.first_name}`.trim();
      db.authUsersById[user.id] = updated;
      return ok(updated);
    }),

    http.post("/api/auth/password-change", async ({ request }) => {
      await sleepFor(scenario);
      if (scenario === "server-error") {
        return fail(503, "IDENTITY_UNAVAILABLE", "Dịch vụ tạm thời không khả dụng.");
      }
      const user = userForToken(db, request);
      if (!user) {
        return fail(401, "AUTHENTICATION_REQUIRED", "Yêu cầu thông tin xác thực để thực hiện thao tác.");
      }
      const body = await request.json() as Record<string, string>;
      if (body.old_password !== DEMO_PASSWORD) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "old_password", issue: "Your old password was entered incorrectly." }]);
      }
      if (body.new_password1 !== body.new_password2) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "new_password2", issue: "The two password fields didn't match." }]);
      }
      for (const [id, session] of sessions) {
        if (session.userId === user.id) {
          sessions.delete(id);
        }
      }
      setRefreshCookie("", 0);
      return ok(null);
    }),

    http.get("/api/auth/users/me", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return fail(401, "AUTHENTICATION_REQUIRED", "Yêu cầu thông tin xác thực để thực hiện thao tác.");
      }
      return ok(user);
    }),

    http.post("/api/auth/password-set", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return unauthenticated();
      }
      if (user.has_usable_password) {
        return fail(400, "PASSWORD_ALREADY_SET", "Tài khoản đã có mật khẩu. Vui lòng dùng chức năng đổi mật khẩu.");
      }
      const body = await request.json() as Record<string, string>;
      if (body.new_password1 !== body.new_password2) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "new_password2", issue: "The two password fields didn't match." }]);
      }
      db.authUsersById[user.id] = { ...user, has_usable_password: true };
      revokeAllSessions(user.id);
      return ok(null);
    }),

    http.post("/api/auth/users/me/email-change/request", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return unauthenticated();
      }
      const body = await request.json() as { new_email?: string; current_password?: string };
      if (user.has_usable_password && body.current_password !== DEMO_PASSWORD) {
        return fail(400, "INCORRECT_CURRENT_PASSWORD", "Mật khẩu hiện tại không đúng.");
      }
      const newEmail = (body.new_email ?? "").trim().toLowerCase();
      if (
        newEmail === user.email.toLowerCase() ||
        Object.values(db.authUsersById).some((candidate) => candidate.email.toLowerCase() === newEmail)
      ) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "new_email", issue: "Địa chỉ email này đã được sử dụng bởi tài khoản khác." }]);
      }
      pendingEmailChange = { userId: user.id, newEmail };
      return ok({ new_email: newEmail, expires_in: 1800 });
    }),

    http.post("/api/auth/users/me/email-change/confirm", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return unauthenticated();
      }
      const body = await request.json() as { token?: string };
      if (body.token !== MOCK_EMAIL_CHANGE_TOKEN || pendingEmailChange?.userId !== user.id) {
        return fail(400, "INVALID_EMAIL_CHANGE_TOKEN", "Mã xác minh đổi email không hợp lệ hoặc đã được sử dụng.");
      }
      const updated = { ...user, email: pendingEmailChange.newEmail };
      db.authUsersById[user.id] = updated;
      pendingEmailChange = null;
      return ok(updated);
    }),

    http.delete("/api/auth/users/me", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return unauthenticated();
      }
      const body = await request.json().catch(() => ({})) as { current_password?: string };
      if (user.has_usable_password && body.current_password !== DEMO_PASSWORD) {
        return fail(400, "INCORRECT_CURRENT_PASSWORD", "Mật khẩu hiện tại không đúng.");
      }
      revokeAllSessions(user.id);
      return ok({ user_id: user.id, account_status: "DELETED", deleted_at: new Date().toISOString() });
    }),

    http.post("/api/auth/users/me/avatar/presigned-url", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return unauthenticated();
      }
      const body = await request.json() as { content_type?: string; file_size?: number };
      const extension = AVATAR_EXTENSIONS[body.content_type ?? ""];
      if (!extension) {
        return fail(400, "INVALID_IMAGE_TYPE", "Chỉ hỗ trợ JPEG, PNG hoặc WebP.");
      }
      if ((body.file_size ?? 0) > 5 * 1024 * 1024) {
        return fail(400, "FILE_SIZE_EXCEEDS_LIMIT", "Ảnh không được vượt 5 MB.");
      }
      const fileKey = `avatars/${user.id}/1700000000_${"a".repeat(32)}.${extension}`;
      const mime = body.content_type ?? "image/png";
      return ok({
        upload_url: `${MOCK_STORAGE_ORIGIN}/${fileKey}`,
        public_url: `${MOCK_STORAGE_ORIGIN}/${fileKey}`,
        file_key: fileKey,
        headers: { "Content-Type": mime, "If-None-Match": "*" },
        expires_in: 600,
      });
    }),

    http.put(`${MOCK_STORAGE_ORIGIN}/avatars/*`, () => new HttpResponse(null, { status: 200 })),

    http.post("/api/auth/users/me/avatar/confirm", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return unauthenticated();
      }
      const body = await request.json() as { file_key?: string };
      if (!body.file_key?.startsWith(`avatars/${user.id}/`)) {
        return fail(400, "INVALID_UPLOAD_REFERENCE", "Thông tin ảnh tải lên không hợp lệ.");
      }
      const avatarUrl = `${MOCK_STORAGE_ORIGIN}/${body.file_key}`;
      db.authUsersById[user.id] = { ...user, avatar_url: avatarUrl };
      return ok({ avatar_url: avatarUrl });
    }),

    http.delete("/api/auth/users/me/avatar", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return unauthenticated();
      }
      db.authUsersById[user.id] = { ...user, avatar_url: null };
      return ok({ avatar_url: null });
    }),

    http.post("/api/auth/oauth/google/start", async ({ request }) => {
      await sleepFor(scenario);
      const body = await request.json() as { redirect_uri?: string };
      if (!body.redirect_uri?.endsWith("/auth/google/callback")) {
        return fail(400, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ.",
          [{ field: "redirect_uri", issue: "Địa chỉ quay lại sau đăng nhập không được chấp nhận." }]);
      }
      const callback = new URLSearchParams({ code: MOCK_GOOGLE_CODE, state: MOCK_GOOGLE_STATE });
      return ok({ authorization_url: `${body.redirect_uri}?${callback.toString()}`, expires_in: 600 });
    }),

    http.post("/api/auth/oauth/google", async ({ request }) => {
      await sleepFor(scenario);
      const body = await request.json() as { code?: string; state?: string };
      if (body.code !== MOCK_GOOGLE_CODE || body.state !== MOCK_GOOGLE_STATE) {
        return fail(400, "OAUTH_AUTHENTICATION_FAILED", "Không thể xác minh tài khoản đăng nhập bên ngoài.");
      }
      const base = MOCK_USERS.find((candidate) => candidate.roles.includes("STUDENT"));
      if (!base) {
        return fail(400, "OAUTH_AUTHENTICATION_FAILED", "Không thể xác minh tài khoản đăng nhập bên ngoài.");
      }
      const user = { ...(db.authUsersById[base.id] ?? base), linked_providers: ["google"] };
      db.authUsersById[user.id] = user;
      return ok({ access: openSession(user.id, "Google OAuth"), refresh: "", user });
    }),

    http.delete("/api/auth/oauth/google", async ({ request }) => {
      await sleepFor(scenario);
      const user = userForToken(db, request);
      if (!user) {
        return unauthenticated();
      }
      if (!user.has_usable_password) {
        return fail(400, "CANNOT_UNLINK_ONLY_AUTH_METHOD", "Vui lòng đặt mật khẩu trước khi hủy liên kết Google.");
      }
      db.authUsersById[user.id] = {
        ...user,
        linked_providers: user.linked_providers.filter((provider) => provider !== "google"),
      };
      return ok(null);
    }),
  ];
}
