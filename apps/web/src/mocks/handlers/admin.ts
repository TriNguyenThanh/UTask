import { delay, http, HttpResponse, type HttpHandler } from "msw";

import type { MockRepository } from "@/mocks/data/storage";
import type { MockScenario } from "@/mocks/scenarios";
import { buildMockAuthUser } from "@/mocks/data/authUsers";
import type { AuthUser } from "@/features/auth/types";
import type { AdminUserDto, AdminUserDetailDto, AdminSessionDto, AdminAuditLogDto } from "@/lib/api/identity/admin";

const ROOT = "/api/auth/admin";

function ok<T>(data: T, meta?: unknown) {
  return HttpResponse.json({ success: true, message: "OK", data, meta: meta ?? null, error: null });
}

function fail(status: number, code: string, message: string) {
  return HttpResponse.json(
    { success: false, message, data: null, meta: null, error: { code, details: [] } },
    { status },
  );
}

function sleepFor(scenario: MockScenario): Promise<void> | undefined {
  return scenario === "slow-network" ? delay(1200) : undefined;
}

/** Seed audit log entries for the mock */
function makeSeedAuditLogs(): AdminAuditLogDto[] {
  return [
    {
      id: "al-0001",
      actor_id: "00000000-0000-4000-8000-000000000a01",
      action: "user.role.add",
      target_user_id: "00000000-0000-4000-8000-000000000001",
      ip_address: "127.0.0.1",
      user_agent: "Mozilla/5.0",
      details: { role: "TEACHER" },
      created_at: "2026-10-01T08:00:00Z",
    },
    {
      id: "al-0002",
      actor_id: "00000000-0000-4000-8000-000000000a01",
      action: "user.status.suspend",
      target_user_id: "00000000-0000-4000-8000-000000000002",
      ip_address: "127.0.0.1",
      user_agent: "Mozilla/5.0",
      details: { reason: "Policy violation" },
      created_at: "2026-10-02T09:30:00Z",
    },
    {
      id: "al-0003",
      actor_id: null,
      action: "user.login.locked",
      target_user_id: "00000000-0000-4000-8000-000000000003",
      ip_address: "203.0.113.5",
      user_agent: "curl/7.68.0",
      details: { attempts: 5 },
      created_at: "2026-10-03T14:00:00Z",
    },
  ];
}

/** Map AuthUser to AdminUserDto */
function toAdminUserDto(user: AuthUser): AdminUserDto {
  return {
    id: user.id,
    email: user.email,
    username: user.username,
    student_id: user.student_id,
    display_name: user.display_name,
    account_status: "ACTIVE",
    is_email_verified: true,
    roles: [...user.roles],
    last_login_at: "2026-11-01T08:00:00Z",
    created_at: user.created_at,
    deleted_at: null,
  };
}

function toAdminUserDetailDto(user: AuthUser): AdminUserDetailDto {
  return {
    ...toAdminUserDto(user),
    avatar_url: null,
    first_name: user.first_name,
    last_name: user.last_name,
    phone_number: null,
    bio: null,
    github_username: null,
    academic_year: null,
    faculty: null,
    timezone: "Asia/Ho_Chi_Minh",
    has_usable_password: true,
    linked_providers: [],
    is_login_locked: false,
    failed_login_attempts: 0,
    locked_until: null,
    active_sessions_count: 1,
  };
}

/** Build a paginated meta object */
function paginatedMeta(total: number, page: number, limit: number) {
  return {
    page,
    limit,
    total,
    total_pages: Math.ceil(total / limit),
  };
}

export function createAdminHandlers(
  scenario: MockScenario,
  repository: MockRepository,
): HttpHandler[] {
  const { db } = repository;
  const auditLogs: AdminAuditLogDto[] = makeSeedAuditLogs();

  // Track per-user mutable state: roles, status, is_locked
  const userRoles: Record<string, string[]> = {};
  const userStatus: Record<string, string> = {};
  const userLocked: Record<string, boolean> = {};
  const deletedUsers = new Set<string>();

  function getEffectiveRoles(userId: string): string[] {
    if (userId in userRoles) return userRoles[userId];
    const user = db.authUsersById[userId];
    return user ? [...user.roles] : [];
  }

  return [
    // ─── GET /admin/users ─────────────────────────────────────────────────
    http.get(`${ROOT}/users`, async ({ request }) => {
      await sleepFor(scenario);
      const url = new URL(request.url);
      const search = url.searchParams.get("search")?.toLowerCase() ?? "";
      const roleFilter = url.searchParams.get("role");
      const statusFilter = url.searchParams.get("status");
      const deleted = url.searchParams.get("deleted") ?? "active";
      const page = Number(url.searchParams.get("page") ?? "1");
      const limit = Number(url.searchParams.get("limit") ?? "20");

      let users = Object.values(db.authUsersById).map(toAdminUserDto).map((u) => ({
        ...u,
        roles: getEffectiveRoles(u.id),
        account_status: (userStatus[u.id] ?? u.account_status) as typeof u.account_status,
        deleted_at: deletedUsers.has(u.id) ? "2026-12-01T00:00:00Z" : null,
      }));

      if (deleted === "active") users = users.filter((u) => !u.deleted_at);
      else if (deleted === "deleted") users = users.filter((u) => !!u.deleted_at);

      if (search) {
        users = users.filter(
          (u) =>
            u.display_name.toLowerCase().includes(search) ||
            u.email.toLowerCase().includes(search),
        );
      }
      if (roleFilter) {
        users = users.filter((u) => u.roles.includes(roleFilter));
      }
      if (statusFilter) {
        users = users.filter((u) => u.account_status === statusFilter);
      }

      const total = users.length;
      const start = (page - 1) * limit;
      const pageData = users.slice(start, start + limit);

      return ok(pageData, paginatedMeta(total, page, limit));
    }),

    // ─── POST /admin/users ────────────────────────────────────────────────
    http.post(`${ROOT}/users`, async ({ request }) => {
      await sleepFor(scenario);
      const body = await request.json() as Record<string, unknown>;
      const email = String(body.email ?? "").toLowerCase();
      if (!email) return fail(400, "VALIDATION_ERROR", "Email là bắt buộc.");
      const existing = Object.values(db.authUsersById).find((u) => u.email.toLowerCase() === email);
      if (existing) return fail(409, "DUPLICATE_EMAIL", "Email đã được sử dụng.");
      const id = `mock-admin-${Date.now()}`;
      const newUser = buildMockAuthUser({
        id,
        email,
        display_name: `${String(body.last_name ?? "")} ${String(body.first_name ?? "")}`.trim() || email,
        roles: ((body.roles as string[] | undefined) ?? ["STUDENT"]) as AuthUser["roles"],
      });
      db.authUsersById[id] = newUser;
      return HttpResponse.json(
        { success: true, message: "Tạo tài khoản thành công.", data: toAdminUserDetailDto(newUser), meta: null, error: null },
        { status: 201 },
      );
    }),

    // ─── GET /admin/users/:id ─────────────────────────────────────────────
    http.get(`${ROOT}/users/:userId`, async ({ params, request }) => {
      await sleepFor(scenario);
      // Skip if URL contains /sessions/ or /roles or /status or /unlock-login
      const url = new URL(request.url);
      const tail = url.pathname.replace(`${ROOT}/users/`, "");
      if (tail.includes("/")) return; // let other handlers catch sub-routes
      const user = db.authUsersById[params.userId as string];
      if (!user) return fail(404, "RESOURCE_NOT_FOUND", "Người dùng không tồn tại.");
      const detail = toAdminUserDetailDto(user);
      detail.roles = getEffectiveRoles(user.id);
      detail.account_status = (userStatus[user.id] ?? detail.account_status) as typeof detail.account_status;
      detail.is_login_locked = userLocked[user.id] ?? false;
      return ok(detail);
    }),

    // ─── PATCH /admin/users/:id ───────────────────────────────────────────
    http.patch(`${ROOT}/users/:userId`, async ({ params, request }) => {
      await sleepFor(scenario);
      const url = new URL(request.url);
      if (url.pathname.includes("/status") || url.pathname.includes("/unlock-login")) return;
      const user = db.authUsersById[params.userId as string];
      if (!user) return fail(404, "RESOURCE_NOT_FOUND", "Người dùng không tồn tại.");
      return ok(toAdminUserDetailDto(user));
    }),

    // ─── DELETE /admin/users/:id ──────────────────────────────────────────
    http.delete(`${ROOT}/users/:userId`, async ({ params, request }) => {
      await sleepFor(scenario);
      const url = new URL(request.url);
      if (url.pathname.includes("/sessions/")) return;
      const user = db.authUsersById[params.userId as string];
      if (!user) return fail(404, "RESOURCE_NOT_FOUND", "Người dùng không tồn tại.");
      deletedUsers.add(params.userId as string);
      return ok({ user_id: user.id, account_status: "ACTIVE", deleted_at: new Date().toISOString() });
    }),

    // ─── POST /admin/users/:id/roles ──────────────────────────────────────
    http.post(`${ROOT}/users/:userId/roles`, async ({ params, request }) => {
      await sleepFor(scenario);
      const body = await request.json() as { role_code: string };
      const user = db.authUsersById[params.userId as string];
      if (!user) return fail(404, "RESOURCE_NOT_FOUND", "Người dùng không tồn tại.");
      const roles = getEffectiveRoles(params.userId as string);
      if (!roles.includes(body.role_code)) roles.push(body.role_code);
      userRoles[params.userId as string] = roles;
      return ok({ user_id: user.id, roles });
    }),

    // ─── DELETE /admin/users/:id/roles ───────────────────────────────────
    http.delete(`${ROOT}/users/:userId/roles`, async ({ params, request }) => {
      await sleepFor(scenario);
      const body = await request.json() as { role_code: string };
      const user = db.authUsersById[params.userId as string];
      if (!user) return fail(404, "RESOURCE_NOT_FOUND", "Người dùng không tồn tại.");
      const roles = getEffectiveRoles(params.userId as string).filter((r) => r !== body.role_code);
      userRoles[params.userId as string] = roles;
      return ok({ user_id: user.id, roles });
    }),

    // ─── PATCH /admin/users/:id/status ───────────────────────────────────
    http.patch(`${ROOT}/users/:userId/status`, async ({ params, request }) => {
      await sleepFor(scenario);
      const body = await request.json() as { status?: string };
      const user = db.authUsersById[params.userId as string];
      if (!user) return fail(404, "RESOURCE_NOT_FOUND", "Người dùng không tồn tại.");
      if (body.status) userStatus[params.userId as string] = body.status;
      return ok({
        user_id: user.id,
        account_status: body.status ?? "ACTIVE",
        deleted_at: null,
      });
    }),

    // ─── POST /admin/users/:id/unlock-login ───────────────────────────────
    http.post(`${ROOT}/users/:userId/unlock-login`, async ({ params }) => {
      await sleepFor(scenario);
      const user = db.authUsersById[params.userId as string];
      if (!user) return fail(404, "RESOURCE_NOT_FOUND", "Người dùng không tồn tại.");
      userLocked[params.userId as string] = false;
      return ok({ user_id: user.id, is_login_locked: false, cleared_attempts: 3 });
    }),

    // ─── GET /admin/users/:id/sessions ───────────────────────────────────
    http.get(`${ROOT}/users/:userId/sessions`, async ({ params, request }) => {
      await sleepFor(scenario);
      const url = new URL(request.url);
      if (url.pathname.includes("revoke-all")) return;
      const user = db.authUsersById[params.userId as string];
      if (!user) return fail(404, "RESOURCE_NOT_FOUND", "Người dùng không tồn tại.");
      const sessions: AdminSessionDto[] = [
        {
          id: `sess-${params.userId}-01`,
          token_family: `fam-${params.userId}-01`,
          device_name: "Chrome on Windows",
          ip_address: "127.0.0.1",
          user_agent: "Mozilla/5.0 Chrome",
          is_revoked: false,
          revoked_at: null,
          revoked_reason: null,
          created_at: "2026-11-01T08:00:00Z",
          expires_at: "2026-12-01T08:00:00Z",
        },
      ];
      return ok(sessions);
    }),

    // ─── DELETE /admin/users/:id/sessions/:sid ────────────────────────────
    http.delete(`${ROOT}/users/:userId/sessions/:sessionId`, async ({ params }) => {
      await sleepFor(scenario);
      return ok({
        user_id: params.userId,
        session_id: params.sessionId,
        revoked: true,
      });
    }),

    // ─── POST /admin/users/:id/sessions/revoke-all ────────────────────────
    http.post(`${ROOT}/users/:userId/sessions/revoke-all`, async ({ params }) => {
      await sleepFor(scenario);
      return ok({ user_id: params.userId, revoked_sessions_count: 1 });
    }),

    // ─── GET /admin/audit-logs ────────────────────────────────────────────
    http.get("/api/auth/admin/audit-logs", async ({ request }) => {
      await sleepFor(scenario);
      const url = new URL(request.url);
      const targetUserId = url.searchParams.get("target_user_id");
      const action = url.searchParams.get("action");
      const actorId = url.searchParams.get("actor_id");
      const createdFrom = url.searchParams.get("created_from");
      const createdTo = url.searchParams.get("created_to");
      const page = Number(url.searchParams.get("page") ?? "1");
      const limit = Number(url.searchParams.get("limit") ?? "20");

      let filtered = [...auditLogs];
      if (targetUserId) filtered = filtered.filter((l) => l.target_user_id === targetUserId);
      if (action) filtered = filtered.filter((l) => l.action.includes(action));
      if (actorId) filtered = filtered.filter((l) => l.actor_id === actorId);
      if (createdFrom) filtered = filtered.filter((l) => l.created_at >= createdFrom);
      if (createdTo) filtered = filtered.filter((l) => l.created_at <= createdTo);

      const total = filtered.length;
      const start = (page - 1) * limit;
      const pageData = filtered.slice(start, start + limit);

      return ok(pageData, paginatedMeta(total, page, limit));
    }),
  ];
}
