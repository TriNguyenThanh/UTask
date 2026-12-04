/**
 * Admin endpoints for Identity Service (`/api/auth/admin/*`).
 * All endpoints require the SYSTEM_ADMIN role.
 */
import type { ApiClient } from "@/lib/api/client";
import type { Role } from "@/lib/api/identity/dto";
export type { Role } from "@/lib/api/identity/dto";

const ROOT = "/api/auth/admin";

// ─── DTOs ──────────────────────────────────────────────────────────────────

export type AccountStatus = "PENDING_ACTIVATION" | "ACTIVE" | "SUSPENDED";
export type DeletedFilter = "active" | "deleted" | "all";

export interface AdminUserDto {
  id: string;
  email: string;
  username: string;
  student_id: string | null;
  display_name: string;
  account_status: AccountStatus;
  is_email_verified: boolean;
  roles: string[];
  last_login_at: string | null;
  created_at: string;
  deleted_at: string | null;
}

export interface AdminUserDetailDto extends AdminUserDto {
  avatar_url: string | null;
  first_name: string;
  last_name: string;
  phone_number: string | null;
  bio: string | null;
  github_username: string | null;
  academic_year: string | null;
  faculty: string | null;
  timezone: string;
  has_usable_password: boolean;
  linked_providers: string[];
  is_login_locked: boolean;
  failed_login_attempts: number;
  locked_until: string | null;
  active_sessions_count: number;
}

export interface AdminSessionDto {
  id: string;
  token_family: string;
  device_name: string;
  ip_address: string;
  user_agent: string;
  is_revoked: boolean;
  revoked_at: string | null;
  revoked_reason: string | null;
  created_at: string;
  expires_at: string;
}

export interface AdminAuditLogDto {
  id: string;
  actor_id: string | null;
  action: string;
  target_user_id: string | null;
  ip_address: string;
  user_agent: string;
  details: unknown;
  created_at: string;
}

export interface AdminCreateUserInput {
  email: string;
  username?: string | null;
  first_name?: string;
  last_name?: string;
  student_id?: string | null;
  roles?: Role[];
  password?: string | null;
  send_activation_email?: boolean;
}

export interface PaginatedMeta {
  page: number;
  limit: number;
  total: number;
  total_pages: number;
}

export interface AdminUsersListParams {
  search?: string;
  role?: Role;
  status?: AccountStatus;
  deleted?: DeletedFilter;
  page?: number;
  limit?: number;
}

export interface AdminAuditLogsParams {
  action?: string;
  actor_id?: string;
  target_user_id?: string;
  created_from?: string;
  created_to?: string;
  page?: number;
  limit?: number;
}

// ─── Helpers ───────────────────────────────────────────────────────────────

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      qs.set(k, String(v));
    }
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

// ─── Endpoints ─────────────────────────────────────────────────────────────

export async function listAdminUsers(
  client: ApiClient,
  params: AdminUsersListParams = {},
): Promise<{ users: AdminUserDto[]; meta: PaginatedMeta }> {
  const qs = buildQuery({
    search: params.search,
    role: params.role,
    status: params.status,
    deleted: params.deleted,
    page: params.page ?? 1,
    limit: params.limit ?? 20,
  });
  const { data, meta } = await client.requestEnvelope<AdminUserDto[]>(`${ROOT}/users${qs}`);
  return { users: data, meta: meta as PaginatedMeta };
}

export async function createAdminUser(
  client: ApiClient,
  input: AdminCreateUserInput,
): Promise<AdminUserDetailDto> {
  const { data } = await client.requestEnvelope<AdminUserDetailDto>(`${ROOT}/users`, {
    method: "POST",
    body: input,
  });
  return data;
}

export async function getAdminUser(client: ApiClient, userId: string): Promise<AdminUserDetailDto> {
  const { data } = await client.requestEnvelope<AdminUserDetailDto>(
    `${ROOT}/users/${encodeURIComponent(userId)}`,
  );
  return data;
}

export interface AdminUserPatch {
  student_id?: string | null;
  first_name?: string;
  last_name?: string;
  phone_number?: string | null;
  bio?: string | null;
  academic_year?: string | null;
  faculty?: string | null;
  timezone?: string;
}

export async function patchAdminUser(
  client: ApiClient,
  userId: string,
  patch: AdminUserPatch,
): Promise<AdminUserDetailDto> {
  const { data } = await client.requestEnvelope<AdminUserDetailDto>(
    `${ROOT}/users/${encodeURIComponent(userId)}`,
    { method: "PATCH", body: patch },
  );
  return data;
}

export async function softDeleteAdminUser(client: ApiClient, userId: string): Promise<void> {
  await client.requestEnvelope<unknown>(`${ROOT}/users/${encodeURIComponent(userId)}`, {
    method: "DELETE",
  });
}

export async function addAdminUserRole(
  client: ApiClient,
  userId: string,
  roleCode: Role,
): Promise<{ user_id: string; roles: string[] }> {
  const { data } = await client.requestEnvelope<{ user_id: string; roles: string[] }>(
    `${ROOT}/users/${encodeURIComponent(userId)}/roles`,
    { method: "POST", body: { role_code: roleCode } },
  );
  return data;
}

export async function removeAdminUserRole(
  client: ApiClient,
  userId: string,
  roleCode: Role,
): Promise<{ user_id: string; roles: string[] }> {
  const { data } = await client.requestEnvelope<{ user_id: string; roles: string[] }>(
    `${ROOT}/users/${encodeURIComponent(userId)}/roles`,
    { method: "DELETE", body: { role_code: roleCode } },
  );
  return data;
}

export async function changeAdminUserStatus(
  client: ApiClient,
  userId: string,
  status: "ACTIVE" | "SUSPENDED",
  options?: { restore_deleted?: boolean; reset_lockout?: boolean; reason?: string },
): Promise<{ user_id: string; account_status: string; deleted_at: string | null }> {
  const { data } = await client.requestEnvelope<{
    user_id: string;
    account_status: string;
    deleted_at: string | null;
  }>(`${ROOT}/users/${encodeURIComponent(userId)}/status`, {
    method: "PATCH",
    body: { status, ...options },
  });
  return data;
}

export async function unlockAdminUserLogin(
  client: ApiClient,
  userId: string,
): Promise<{ user_id: string; is_login_locked: boolean; cleared_attempts: number }> {
  const { data } = await client.requestEnvelope<{
    user_id: string;
    is_login_locked: boolean;
    cleared_attempts: number;
  }>(`${ROOT}/users/${encodeURIComponent(userId)}/unlock-login`, { method: "POST", body: {} });
  return data;
}

export async function listAdminUserSessions(
  client: ApiClient,
  userId: string,
  includeRevoked = false,
): Promise<AdminSessionDto[]> {
  const qs = includeRevoked ? "?include_revoked=true" : "";
  const { data } = await client.requestEnvelope<AdminSessionDto[]>(
    `${ROOT}/users/${encodeURIComponent(userId)}/sessions${qs}`,
  );
  return data;
}

export async function revokeAdminUserSession(
  client: ApiClient,
  userId: string,
  sessionId: string,
): Promise<void> {
  await client.requestEnvelope<unknown>(
    `${ROOT}/users/${encodeURIComponent(userId)}/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" },
  );
}

export async function revokeAllAdminUserSessions(
  client: ApiClient,
  userId: string,
): Promise<{ user_id: string; revoked_sessions_count: number }> {
  const { data } = await client.requestEnvelope<{
    user_id: string;
    revoked_sessions_count: number;
  }>(`${ROOT}/users/${encodeURIComponent(userId)}/sessions/revoke-all`, {
    method: "POST",
    body: {},
  });
  return data;
}

export async function listAdminAuditLogs(
  client: ApiClient,
  params: AdminAuditLogsParams = {},
): Promise<{ logs: AdminAuditLogDto[]; meta: PaginatedMeta }> {
  const qs = buildQuery({
    action: params.action,
    actor_id: params.actor_id,
    target_user_id: params.target_user_id,
    created_from: params.created_from,
    created_to: params.created_to,
    page: params.page ?? 1,
    limit: params.limit ?? 20,
  });
  const { data, meta } = await client.requestEnvelope<AdminAuditLogDto[]>(
    `/api/auth/admin/audit-logs${qs}`,
  );
  return { logs: data, meta: meta as PaginatedMeta };
}
