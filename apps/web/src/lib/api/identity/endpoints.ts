import type { ApiClient } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type {
  AvatarPresignDataDto,
  AvatarPresignDto,
  CurrentUserDto,
  EmailChangeRequestDataDto,
  EmailChangeRequestDto,
  GoogleLoginDto,
  LoginDataDto,
  LogoutAllDataDto,
  ActivateDto,
  OAuthStartDataDto,
  PasswordResetConfirmDto,
  PasswordSetDto,
  RegisterDataDto,
  RegisterDto,
  PasswordChangeDto,
  ProfilePatchDto,
  PublicUserDto,
  RefreshDataDto,
  SelfDeleteAccountDto,
  SessionDto,
  UserSearchDto,
} from "@/lib/api/identity/dto";

const ROOT = "/api/auth";

export interface LoginInput {
  email: string;
  password: string;
  deviceName: string;
}

export async function login(client: ApiClient, input: LoginInput) {
  const { data } = await client.requestEnvelope<LoginDataDto>(`${ROOT}/login`, {
    method: "POST",
    body: { email: input.email, password: input.password, device_name: input.deviceName },
  });
  return { accessToken: data.access, user: data.user };
}

export async function listSessions(client: ApiClient) {
  const { data } = await client.requestEnvelope<SessionDto[]>(`${ROOT}/sessions`);
  return data;
}

export async function revokeSession(client: ApiClient, sessionId: string) {
  await client.requestEnvelope<null>(`${ROOT}/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
}

export async function getMe(client: ApiClient) {
  const { data } = await client.requestEnvelope<CurrentUserDto>(`${ROOT}/users/me`);
  return data;
}

function csrfHeaders(csrfToken: string | null): HeadersInit | undefined {
  return csrfToken ? { "X-CSRFToken": csrfToken } : undefined;
}

/** Cookie `refresh_token` (HttpOnly) tự đính kèm; backend bắt CSRF khi có cookie. */
export async function refresh(client: ApiClient, csrfToken: string | null) {
  const { data } = await client.requestEnvelope<RefreshDataDto>(`${ROOT}/refresh`, {
    method: "POST",
    body: {},
    headers: csrfHeaders(csrfToken),
  });
  return { accessToken: data.access };
}

/** Thu hồi phiên hiện tại. Backend cần `X-CSRFToken` khi request mang cookie `refresh_token`. */
export async function logout(client: ApiClient, csrfToken: string | null): Promise<void> {
  await client.requestEnvelope<unknown>(`${ROOT}/logout`, {
    method: "POST",
    body: {},
    headers: csrfHeaders(csrfToken),
  });
}

export async function logoutAll(client: ApiClient, csrfToken: string | null) {
  const { data } = await client.requestEnvelope<LogoutAllDataDto>(`${ROOT}/logout-all`, {
    method: "POST",
    body: {},
    headers: csrfHeaders(csrfToken),
  });
  return data.revoked_sessions_count;
}

/** Backend trả hồ sơ đầy đủ sau khi sửa. */
export async function patchMe(client: ApiClient, body: ProfilePatchDto) {
  const { data } = await client.requestEnvelope<CurrentUserDto>(`${ROOT}/users/me`, { method: "PATCH", body });
  return data;
}

/** Thành công thì mọi phiên của tài khoản bị thu hồi. */
export async function changePassword(client: ApiClient, body: PasswordChangeDto) {
  await client.requestEnvelope<unknown>(`${ROOT}/password-change`, { method: "POST", body });
}

export async function register(client: ApiClient, body: RegisterDto) {
  const { data } = await client.requestEnvelope<RegisterDataDto>(`${ROOT}/register`, { method: "POST", body });
  return data;
}

export async function activate(client: ApiClient, body: ActivateDto) {
  await client.requestEnvelope<unknown>(`${ROOT}/activate`, { method: "POST", body });
}

export async function resendActivation(client: ApiClient, email: string) {
  await client.requestEnvelope<unknown>(`${ROOT}/activation/resend`, { method: "POST", body: { email } });
}

export async function requestPasswordReset(client: ApiClient, email: string) {
  await client.requestEnvelope<unknown>(`${ROOT}/password-reset/request`, { method: "POST", body: { email } });
}

export async function confirmPasswordReset(client: ApiClient, body: PasswordResetConfirmDto) {
  await client.requestEnvelope<unknown>(`${ROOT}/password-reset/confirm`, { method: "POST", body });
}

/** Backend giới hạn 100 id mỗi lần gọi. */
const USERS_BATCH_LIMIT = 100;

/** Tra cứu hồ sơ công khai theo id; id không tồn tại bị bỏ qua. */
export async function usersBatch(client: ApiClient, userIds: readonly string[]) {
  const unique = [...new Set(userIds)];
  const users: PublicUserDto[] = [];
  for (let start = 0; start < unique.length; start += USERS_BATCH_LIMIT) {
    const { data } = await client.requestEnvelope<{ users: PublicUserDto[] }>(`${ROOT}/users/batch`, {
      method: "POST",
      body: { user_ids: unique.slice(start, start + USERS_BATCH_LIMIT) },
    });
    users.push(...data.users);
  }
  return users;
}

export interface UserSearchParams {
  q: string;
  role?: string;
  limit?: number;
}

/** Tìm kiếm người dùng theo từ khóa (tối thiểu 2 ký tự). `role` lọc theo vai trò toàn cục. */
export async function searchUsers(client: ApiClient, params: UserSearchParams): Promise<UserSearchDto[]> {
  const search = new URLSearchParams({ q: params.q });
  if (params.role) search.set("role", params.role);
  if (params.limit !== undefined) search.set("limit", String(params.limit));
  const { data } = await client.requestEnvelope<{ users: UserSearchDto[] }>(
    `${ROOT}/users/search?${search.toString()}`,
  );
  return data.users;
}

/** Đặt mật khẩu lần đầu cho tài khoản đăng nhập bằng Google. Backend từ chối khi tài khoản đã có mật khẩu. */
export async function setPassword(client: ApiClient, body: PasswordSetDto) {
  await client.requestEnvelope<null>(`${ROOT}/password-set`, { method: "POST", body });
}

export async function requestEmailChange(client: ApiClient, body: EmailChangeRequestDto) {
  const { data } = await client.requestEnvelope<EmailChangeRequestDataDto>(`${ROOT}/users/me/email-change/request`, {
    method: "POST",
    body,
  });
  return data;
}

/** Trả hồ sơ đầy đủ với email mới. */
export async function confirmEmailChange(client: ApiClient, token: string) {
  const { data } = await client.requestEnvelope<CurrentUserDto>(`${ROOT}/users/me/email-change/confirm`, {
    method: "POST",
    body: { token },
  });
  return data;
}

/** Vô hiệu hóa tài khoản của chính mình; backend xóa cookie phiên trong cùng phản hồi. */
export async function deleteMyAccount(client: ApiClient, body: SelfDeleteAccountDto) {
  await client.requestEnvelope<unknown>(`${ROOT}/users/me`, { method: "DELETE", body });
}

/** Chỉ có khi backend bật `IDENTITY_AVATAR_ENABLED`; khi tắt, các đường dẫn này trả 404. */
export async function presignAvatar(client: ApiClient, body: AvatarPresignDto) {
  const { data } = await client.requestEnvelope<AvatarPresignDataDto>(`${ROOT}/users/me/avatar/presigned-url`, {
    method: "POST",
    body,
  });
  return data;
}

/** `PUT` thẳng lên kho lưu trữ (không qua `ApiClient`, không gửi token). Lỗi mạng/CORS → `ApiError` status 0. */
export async function uploadAvatarToStorage(
  presign: Pick<AvatarPresignDataDto, "upload_url" | "headers">,
  file: Blob,
  fetchImpl: typeof fetch = fetch,
) {
  let response: Response;
  const headers: Record<string, string> = {
    "Content-Type": file.type,
    ...(presign.headers ?? {}),
  };
  delete headers["Content-Length"];
  delete headers["content-length"];
  try {
    response = await fetchImpl(presign.upload_url, {
      method: "PUT",
      headers,
      body: file,
    });
  } catch {
    throw new ApiError({ status: 0, message: "Không tải được ảnh lên. Hãy thử lại." });
  }
  if (!response.ok) {
    throw new ApiError({
      status: response.status,
      code: "STORAGE_REJECTED",
      message: "Không tải được ảnh lên. Hãy chọn lại ảnh và thử lại.",
    });
  }
}

/** Trả địa chỉ ảnh đã lưu. */
export async function confirmAvatar(client: ApiClient, fileKey: string) {
  const { data } = await client.requestEnvelope<{ avatar_url: string }>(`${ROOT}/users/me/avatar/confirm`, {
    method: "POST",
    body: { file_key: fileKey },
  });
  return data.avatar_url;
}

export async function deleteAvatar(client: ApiClient) {
  await client.requestEnvelope<unknown>(`${ROOT}/users/me/avatar`, { method: "DELETE" });
}

/** Chỉ có khi backend bật `IDENTITY_GOOGLE_ENABLED`; khi tắt, các đường dẫn này trả 404. `redirectUri` phải khớp cấu hình backend. */
export async function startGoogleOAuth(client: ApiClient, redirectUri: string) {
  const { data } = await client.requestEnvelope<OAuthStartDataDto>(`${ROOT}/oauth/google/start`, {
    method: "POST",
    body: { redirect_uri: redirectUri },
  });
  return data.authorization_url;
}

/** Cookie ngữ cảnh OAuth do `start` đặt (HttpOnly) tự đính kèm; `state` phải đúng với lần `start`. */
export async function loginWithGoogle(client: ApiClient, body: GoogleLoginDto) {
  const { data } = await client.requestEnvelope<LoginDataDto>(`${ROOT}/oauth/google`, { method: "POST", body });
  return { accessToken: data.access, user: data.user };
}

/** Hủy liên kết Google; backend từ chối khi đó là cách đăng nhập duy nhất. */
export async function unlinkGoogle(client: ApiClient) {
  await client.requestEnvelope<unknown>(`${ROOT}/oauth/google`, { method: "DELETE" });
}
