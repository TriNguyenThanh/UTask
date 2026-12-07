import { describe, expect, it } from "vitest";

import { aiErrorMessage } from "@/features/projects/lib/aiErrors";
import { ApiError } from "@/lib/api/errors";

function api(code: string | null, extra: { status?: number; message?: string; retryAfterSeconds?: number } = {}) {
  return new ApiError({ status: extra.status ?? 400, code, message: extra.message ?? "msg", retryAfterSeconds: extra.retryAfterSeconds });
}

describe("aiErrorMessage", () => {
  it("is empty when the user aborted", () => {
    expect(aiErrorMessage(new DOMException("Aborted", "AbortError"))).toBe("");
  });

  it("tells how long to wait when rate limited with a delay", () => {
    expect(aiErrorMessage(api("RATE_LIMITED", { status: 429, retryAfterSeconds: 7 }))).toBe(
      "Bạn gửi yêu cầu AI quá nhanh hoặc còn yêu cầu chưa xong. Thử lại sau 7 giây.",
    );
  });

  it("does not ask the user to wait when the 429 carries no delay (the request hit the AI's own processing limit)", () => {
    expect(aiErrorMessage(api("RATE_LIMITED", { status: 429 }))).toBe(
      "AI đã đạt giới hạn xử lý cho yêu cầu này. Hãy thử lại hoặc rút gọn nội dung.",
    );
  });

  it.each([
    ["AUTHENTICATION_REQUIRED", "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại."],
    ["TARGET_ACCESS_DENIED", "Bạn không có quyền dùng AI cho mục này."],
    ["REQUEST_NOT_FOUND", "Không còn yêu cầu AI này. Hãy tạo yêu cầu mới."],
    ["OUTPUT_VALIDATION_FAILED", "AI chưa tạo được kết quả hợp lệ. Hãy thử lại."],
    ["PROVIDER_UNAVAILABLE", "AI tạm thời không khả dụng. Vui lòng thử lại sau."],
    ["WORKFLOW_TIMEOUT", "AI xử lý quá lâu. Vui lòng thử lại."],
  ])("maps %s", (code, message) => {
    expect(aiErrorMessage(api(code))).toBe(message);
  });

  it.each(["INVALID_INPUT", "INVALID_REQUEST"])("does not echo the server's wording for %s", (code) => {
    expect(aiErrorMessage(api(code, { message: "Request không hợp lệ." }))).toBe(
      "Dữ liệu gửi cho AI không hợp lệ. Hãy kiểm tra lại nội dung đã nhập.",
    );
  });

  it("treats a gateway error page (no error code) as AI being unavailable, never showing its body", () => {
    for (const status of [502, 503, 504]) {
      expect(aiErrorMessage(api(null, { status, message: "<html><body>503 Service Unavailable</body></html>" }))).toBe(
        "AI tạm thời không khả dụng. Vui lòng thử lại sau.",
      );
    }
  });

  it("hides the message of an unknown coded error", () => {
    expect(aiErrorMessage(api("INTERNAL_ERROR", { status: 500, message: "AI Service chưa thể xử lý yêu cầu." }))).toBe(
      "Không gọi được AI. Vui lòng thử lại.",
    );
  });

  it("reports a network failure as a connection problem", () => {
    expect(aiErrorMessage(api("NETWORK_ERROR", { status: 0, message: "Không thể kết nối đến máy chủ." }))).toBe(
      "Không thể kết nối đến máy chủ. Hãy kiểm tra mạng rồi thử lại.",
    );
  });

  it("uses a generic message for non-API errors", () => {
    expect(aiErrorMessage(new Error("x"))).toBe("Không gọi được AI.");
  });
});
