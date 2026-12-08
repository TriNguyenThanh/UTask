import type { ApiError } from "@/lib/api/errors";

const DEFAULT_LOCK_MINUTES = 15;

/** Thông báo đăng nhập; không bao giờ tiết lộ email có tồn tại hay không. */
export function loginErrorMessage(error: ApiError): string {
  if (error.status === 429 || error.code === "RATE_LIMIT_EXCEEDED") {
    const minutes = error.retryAfterSeconds ? Math.ceil(error.retryAfterSeconds / 60) : DEFAULT_LOCK_MINUTES;
    return `Bạn đã đăng nhập sai quá nhiều lần. Thử lại sau ${minutes} phút.`;
  }
  if (error.status === 503 || error.code === "IDENTITY_UNAVAILABLE") {
    return "Dịch vụ đăng nhập tạm thời không khả dụng.";
  }

  // Backend trả email chưa xác minh dưới dạng VALIDATION_ERROR, không phải ACCOUNT_PENDING_ACTIVATION.
  if (error.fieldErrors.non_field_errors?.some((message) => /not verified/i.test(message))) {
    return "Email chưa được xác minh. Hãy kiểm tra email kích hoạt.";
  }

  switch (error.code) {
    case "INVALID_CREDENTIALS":
      return "Email hoặc mật khẩu không đúng.";
    case "ACCOUNT_PENDING_ACTIVATION":
      return "Tài khoản chưa được kích hoạt. Hãy kiểm tra email kích hoạt.";
    case "ACCOUNT_SUSPENDED":
      return "Tài khoản đã bị khóa. Liên hệ quản trị viên.";
    default:
      return error.message;
  }
}

/** Thông báo cho form khôi phục/gửi lại email; không bao giờ báo "đã gửi" khi lỗi. */
export function recoveryErrorMessage(error: ApiError): string {
  if (error.status === 503 || error.code === "IDENTITY_UNAVAILABLE") {
    return "Tính năng tạm thời không khả dụng. Hãy thử lại sau.";
  }
  if (error.status === 429 || error.code === "RATE_LIMIT_EXCEEDED") {
    return "Bạn thao tác quá nhiều lần. Hãy thử lại sau ít phút.";
  }
  return error.message;
}

export const NEUTRAL_RECOVERY_MESSAGE = "Nếu email tồn tại, bạn sẽ nhận được hướng dẫn.";

/** Link kích hoạt sai/hết hạn: backend trả 404 RESOURCE_NOT_FOUND hoặc INVALID_ACTIVATION_TOKEN. */
export function activationErrorMessage(error: ApiError): string {
  switch (error.code) {
    case "ACCOUNT_ALREADY_ACTIVE":
      return "Tài khoản đã kích hoạt. Bạn có thể đăng nhập.";
    case "RESOURCE_NOT_FOUND":
    case "INVALID_ACTIVATION_TOKEN":
      return "Liên kết kích hoạt không hợp lệ hoặc đã hết hạn.";
    default:
      return recoveryErrorMessage(error);
  }
}

/** Token đặt lại mật khẩu sai/hết hạn nằm ở lỗi trường `token` hoặc `uid`. */
export function isInvalidResetLink(error: ApiError): boolean {
  return Boolean(error.fieldErrors.token?.length || error.fieldErrors.uid?.length || error.code === "INVALID_TOKEN");
}

/** Django trả lỗi mật khẩu cũ bằng tiếng Anh; các thông báo lạ giữ nguyên. */
export function oldPasswordMessages(messages: readonly string[] | undefined): string[] | undefined {
  return messages?.map((message) =>
    /old password was entered incorrectly/i.test(message) ? "Mật khẩu hiện tại không đúng." : message,
  );
}

/** Đường dẫn bị tắt phía backend (cờ tính năng) trả 404: coi là tính năng chưa mở, không phải lỗi người dùng. */
function isFeatureOff(error: ApiError): boolean {
  return error.status === 404;
}

/** Lỗi khi bắt đầu hoặc hoàn tất đăng nhập Google. */
export function googleLoginErrorMessage(error: ApiError): string {
  if (isFeatureOff(error)) {
    return "Đăng nhập bằng Google hiện chưa được bật.";
  }
  if (error.status === 429 || error.code === "RATE_LIMIT_EXCEEDED") {
    return "Bạn thao tác quá nhiều lần. Hãy thử lại sau ít phút.";
  }
  switch (error.code) {
    case "OAUTH_PROVIDER_UNAVAILABLE":
      return "Không thể kết nối Google lúc này. Hãy thử lại sau.";
    case "OAUTH_AUTHENTICATION_FAILED":
      return "Không xác minh được tài khoản Google. Hãy thử đăng nhập lại.";
    case "ACCOUNT_PENDING_ACTIVATION":
    case "ACCOUNT_SUSPENDED":
      return loginErrorMessage(error);
    default:
      return error.status === 503
        ? "Dịch vụ đăng nhập tạm thời không khả dụng."
        : "Không thể đăng nhập bằng Google. Hãy thử lại.";
  }
}

/** Lỗi khi hủy liên kết Google; backend từ chối khi Google là cách đăng nhập duy nhất. */
export function unlinkGoogleErrorMessage(error: ApiError): string {
  if (isFeatureOff(error)) {
    return "Tính năng liên kết Google hiện chưa được bật.";
  }
  return "Không thể hủy liên kết Google. Hãy đặt mật khẩu cho tài khoản trước, rồi thử lại.";
}

/** Lỗi gửi yêu cầu đổi email hoặc nhập mã xác minh đổi email. */
export function emailChangeErrorMessage(error: ApiError): string {
  if (error.status === 429 || error.code === "RATE_LIMIT_EXCEEDED") {
    return "Bạn thao tác quá nhiều lần. Hãy thử lại sau ít phút.";
  }
  switch (error.code) {
    case "INCORRECT_CURRENT_PASSWORD":
      return "Mật khẩu hiện tại không đúng.";
    case "INVALID_EMAIL_CHANGE_TOKEN":
      return "Mã xác minh không hợp lệ hoặc đã được dùng.";
    case "EMAIL_CHANGE_TOKEN_EXPIRED":
      return "Mã xác minh đã hết hạn. Hãy gửi yêu cầu đổi email mới.";
    case "EMAIL_ALREADY_EXISTS":
      return "Địa chỉ email này đã được dùng bởi tài khoản khác.";
    default:
      return error.status === 503
        ? "Tính năng tạm thời không khả dụng. Hãy thử lại sau."
        : error.message;
  }
}

/** Lỗi khi vô hiệu hóa tài khoản. */
export function deleteAccountErrorMessage(error: ApiError): string {
  if (error.code === "INCORRECT_CURRENT_PASSWORD") {
    return "Mật khẩu hiện tại không đúng.";
  }
  if (error.status === 429 || error.code === "RATE_LIMIT_EXCEEDED") {
    return "Bạn thao tác quá nhiều lần. Hãy thử lại sau ít phút.";
  }
  return error.message || "Không thể vô hiệu hóa tài khoản. Hãy thử lại.";
}

/** Lỗi khi tải hoặc xóa ảnh đại diện. */
export function avatarErrorMessage(error: ApiError): string {
  if (isFeatureOff(error)) {
    return "Tính năng ảnh đại diện hiện chưa được bật.";
  }
  switch (error.code) {
    case "INVALID_IMAGE_TYPE":
      return "Chỉ hỗ trợ ảnh JPEG, PNG hoặc WebP.";
    case "FILE_SIZE_EXCEEDS_LIMIT":
      return "Ảnh không được vượt quá 5 MB.";
    default:
      return error.status === 0 || error.code === "STORAGE_REJECTED" || error.status === 503
        ? error.message || "Không tải được ảnh lên. Hãy thử lại."
        : "Không thể cập nhật ảnh đại diện. Hãy thử lại.";
  }
}
