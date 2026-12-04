import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useApiClient } from "@/lib/api/ApiClientProvider";
import {
  listAdminUsers,
  getAdminUser,
  createAdminUser,
  softDeleteAdminUser,
  addAdminUserRole,
  removeAdminUserRole,
  changeAdminUserStatus,
  unlockAdminUserLogin,
  listAdminUserSessions,
  revokeAdminUserSession,
  revokeAllAdminUserSessions,
  listAdminAuditLogs,
  patchAdminUser,
  type AdminUsersListParams,
  type AdminAuditLogsParams,
  type AdminCreateUserInput,
  type AdminUserPatch,
  type Role,
} from "@/lib/api/identity/admin";

// ─── Query keys ────────────────────────────────────────────────────────────

export const adminKeys = {
  all: ["admin"] as const,
  users: (params: AdminUsersListParams) => ["admin", "users", params] as const,
  user: (id: string) => ["admin", "user", id] as const,
  sessions: (userId: string, includeRevoked: boolean) =>
    ["admin", "sessions", userId, includeRevoked] as const,
  auditLogs: (params: AdminAuditLogsParams) => ["admin", "audit-logs", params] as const,
};

// ─── Users ─────────────────────────────────────────────────────────────────

export function useAdminUsers(params: AdminUsersListParams = {}) {
  const client = useApiClient();
  return useQuery({
    queryKey: adminKeys.users(params),
    queryFn: () => listAdminUsers(client, params),
  });
}

export function useAdminUser(userId: string) {
  const client = useApiClient();
  return useQuery({
    queryKey: adminKeys.user(userId),
    queryFn: () => getAdminUser(client, userId),
  });
}

export function useAdminCreateUser() {
  const client = useApiClient();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: AdminCreateUserInput) => createAdminUser(client, input),
    onSuccess: () => void qc.invalidateQueries({ queryKey: adminKeys.all }),
  });
}

export function usePatchAdminUser(userId: string) {
  const client = useApiClient();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: AdminUserPatch) =>
      patchAdminUser(client, userId, patch),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: adminKeys.user(userId) });
      void qc.invalidateQueries({ queryKey: adminKeys.all });
    },
  });
}

export function useSoftDeleteAdminUser(userId: string) {
  const client = useApiClient();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => softDeleteAdminUser(client, userId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: adminKeys.user(userId) });
      void qc.invalidateQueries({ queryKey: adminKeys.all });
    },
  });
}

export function useAddAdminUserRole(userId: string) {
  const client = useApiClient();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (roleCode: Role) => addAdminUserRole(client, userId, roleCode),
    onSuccess: () => void qc.invalidateQueries({ queryKey: adminKeys.user(userId) }),
  });
}

export function useRemoveAdminUserRole(userId: string) {
  const client = useApiClient();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (roleCode: Role) => removeAdminUserRole(client, userId, roleCode),
    onSuccess: () => void qc.invalidateQueries({ queryKey: adminKeys.user(userId) }),
  });
}

export function useChangeAdminUserStatus(userId: string) {
  const client = useApiClient();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: {
      status: "ACTIVE" | "SUSPENDED";
      restore_deleted?: boolean;
      reset_lockout?: boolean;
      reason?: string;
    }) => changeAdminUserStatus(client, userId, args.status, args),
    onSuccess: () => void qc.invalidateQueries({ queryKey: adminKeys.user(userId) }),
  });
}

export function useUnlockAdminUserLogin(userId: string) {
  const client = useApiClient();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unlockAdminUserLogin(client, userId),
    onSuccess: () => void qc.invalidateQueries({ queryKey: adminKeys.user(userId) }),
  });
}

// ─── Sessions ──────────────────────────────────────────────────────────────

export function useAdminUserSessions(userId: string, includeRevoked: boolean) {
  const client = useApiClient();
  return useQuery({
    queryKey: adminKeys.sessions(userId, includeRevoked),
    queryFn: () => listAdminUserSessions(client, userId, includeRevoked),
  });
}

export function useRevokeAdminUserSession(userId: string) {
  const client = useApiClient();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => revokeAdminUserSession(client, userId, sessionId),
    onSuccess: () => void qc.invalidateQueries({ queryKey: adminKeys.sessions(userId, true) }),
  });
}

export function useRevokeAllAdminUserSessions(userId: string) {
  const client = useApiClient();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => revokeAllAdminUserSessions(client, userId),
    onSuccess: () => void qc.invalidateQueries({ queryKey: adminKeys.sessions(userId, true) }),
  });
}

// ─── Audit logs ────────────────────────────────────────────────────────────

export function useAdminAuditLogs(params: AdminAuditLogsParams = {}) {
  const client = useApiClient();
  return useQuery({
    queryKey: adminKeys.auditLogs(params),
    queryFn: () => listAdminAuditLogs(client, params),
  });
}
