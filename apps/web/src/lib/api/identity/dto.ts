/**
 * Hợp đồng Identity Service, đối chiếu OpenAPI v1.8 ngày 19/10/2026
 * (`https://utask-api.u-code.dev/api/auth/openapi/`). Giữ snake_case như backend.
 */

export type Role = "STUDENT" | "TEACHER" | "SYSTEM_ADMIN";

export interface CurrentUserDto {
  id: string;
  email: string;
  username: string;
  student_id: string | null;
  display_name: string;
  avatar_url: string | null;
  roles: Role[];
  first_name: string;
  last_name: string;
  phone_number: string | null;
  bio: string | null;
  github_username: string | null;
  academic_year: string | null;
  faculty: string | null;
  timezone: string;
  preferences: Record<string, unknown>;
  created_at: string;
}

/** Phiên đăng nhập của một thiết bị (`Device` trong spec). */
export interface SessionDto {
  id: string;
  token_family: string;
  device_name: string;
  ip_address: string | null;
  is_current: boolean;
  created_at: string;
  expires_at: string;
}

/** `refresh` rỗng vì refresh token nằm trong cookie HttpOnly. */
export interface LoginDataDto {
  access: string;
  refresh: string;
  user: CurrentUserDto;
}

export interface RefreshDataDto {
  access: string;
  access_expiration: string;
}

export interface LogoutAllDataDto {
  revoked_sessions_count: number;
}

/** Trường được phép gửi đến `PATCH /users/me`; email và vai trò vẫn chỉ đọc. */
export interface ProfilePatchDto {
  student_id?: string | null;
  first_name?: string;
  last_name?: string;
  phone_number?: string | null;
  bio?: string | null;
  academic_year?: string | null;
  faculty?: string | null;
  timezone?: string;
}

export interface PasswordChangeDto {
  old_password: string;
  new_password1: string;
  new_password2: string;
}

export interface RegisterDto {
  email: string;
  username: string;
  first_name: string;
  last_name: string;
  password1: string;
  password2: string;
}

export interface RegisterDataDto {
  user: CurrentUserDto;
  account_status: string;
}

/** `key` lấy từ link email; `new_password1/2` chỉ cần với tài khoản do giảng viên tạo (chưa có mật khẩu). */
export interface ActivateDto {
  key: string;
  new_password1?: string;
  new_password2?: string;
}

export interface PasswordResetConfirmDto {
  uid: string;
  token: string;
  new_password1: string;
  new_password2: string;
}

/** Hồ sơ công khai từ `POST /users/batch`. */
export interface PublicUserDto {
  id: string;
  email: string;
  student_id: string | null;
  display_name: string;
  avatar_url: string | null;
  bio: string | null;
  roles: string[];
  account_status: string;
}

/** Kết quả tìm kiếm người dùng từ `GET /users/search`. */
export interface UserSearchDto {
  id: string;
  display_name: string;
  email: string;
  student_id: string | null;
  avatar_url: string | null;
  roles: string[];
}
