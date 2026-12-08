import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import type {
  CurrentUserDto,
  EmailChangeRequestDto,
  PasswordChangeDto,
  PasswordSetDto,
  ProfilePatchDto,
  SelfDeleteAccountDto,
} from "@/lib/api/identity/dto";
import {
  changePassword,
  confirmAvatar,
  confirmEmailChange,
  deleteAvatar,
  deleteMyAccount,
  getMe,
  listSessions,
  patchMe,
  presignAvatar,
  requestEmailChange,
  revokeSession,
  setPassword,
  unlinkGoogle,
  uploadAvatarToStorage,
} from "@/lib/api/identity/endpoints";
import { authKeys } from "@/lib/query/keys";

export function useMe() {
  const client = useApiClient();
  return useQuery({ queryKey: authKeys.me, queryFn: () => getMe(client) });
}

/** Ghi hồ sơ mới nhất vào cache và vào phiên đang hiển thị. */
function useAdoptUser() {
  const queryClient = useQueryClient();
  const { setUser } = useAuth();
  return (user: CurrentUserDto) => {
    queryClient.setQueryData(authKeys.me, user);
    setUser(user);
  };
}

/** Sửa hồ sơ; máy chủ trả bản đầy đủ nên không cần đọc lại và không cập nhật lạc quan. */
export function usePatchMe() {
  const client = useApiClient();
  const adoptUser = useAdoptUser();
  return useMutation({
    mutationFn: (body: ProfilePatchDto) => patchMe(client, body),
    onSuccess: adoptUser,
  });
}

export function useSessions() {
  const client = useApiClient();
  return useQuery({ queryKey: authKeys.sessions, queryFn: () => listSessions(client) });
}

export function useRevokeSession() {
  const client = useApiClient();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => revokeSession(client, sessionId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: authKeys.sessions }),
  });
}

export function useChangePassword() {
  const client = useApiClient();
  return useMutation({ mutationFn: (body: PasswordChangeDto) => changePassword(client, body) });
}

/** Thành công thì mọi phiên của tài khoản bị thu hồi (như đổi mật khẩu); người gọi phải kết thúc phiên cục bộ. */
export function useSetPassword() {
  const client = useApiClient();
  return useMutation({ mutationFn: (body: PasswordSetDto) => setPassword(client, body) });
}

export function useRequestEmailChange() {
  const client = useApiClient();
  return useMutation({ mutationFn: (body: EmailChangeRequestDto) => requestEmailChange(client, body) });
}

export function useConfirmEmailChange() {
  const client = useApiClient();
  const adoptUser = useAdoptUser();
  return useMutation({
    mutationFn: (token: string) => confirmEmailChange(client, token),
    onSuccess: adoptUser,
  });
}

/** Thành công thì tài khoản bị vô hiệu hóa; người gọi phải kết thúc phiên cục bộ. */
export function useDeleteAccount() {
  const client = useApiClient();
  return useMutation({ mutationFn: (body: SelfDeleteAccountDto) => deleteMyAccount(client, body) });
}

/** Xin chỗ tải, tải ảnh lên kho lưu trữ, xác nhận, rồi cập nhật ảnh đại diện đang hiển thị. */
export function useUploadAvatar(current: CurrentUserDto | undefined) {
  const client = useApiClient();
  const adoptUser = useAdoptUser();
  return useMutation({
    mutationFn: async (file: File) => {
      const presign = await presignAvatar(client, {
        file_name: file.name,
        content_type: file.type,
        file_size: file.size,
      });
      await uploadAvatarToStorage(presign, file);
      return confirmAvatar(client, presign.file_key);
    },
    onSuccess: (avatarUrl) => {
      if (current) {
        adoptUser({ ...current, avatar_url: avatarUrl });
      }
    },
  });
}

export function useDeleteAvatar(current: CurrentUserDto | undefined) {
  const client = useApiClient();
  const adoptUser = useAdoptUser();
  return useMutation({
    mutationFn: () => deleteAvatar(client),
    onSuccess: () => {
      if (current) {
        adoptUser({ ...current, avatar_url: null });
      }
    },
  });
}

/** Hủy liên kết Google rồi đọc lại hồ sơ để danh sách liên kết cập nhật. */
export function useUnlinkGoogle() {
  const client = useApiClient();
  const adoptUser = useAdoptUser();
  return useMutation({
    mutationFn: async () => {
      await unlinkGoogle(client);
      return getMe(client);
    },
    onSuccess: adoptUser,
  });
}
