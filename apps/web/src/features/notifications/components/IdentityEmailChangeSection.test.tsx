import { screen } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { http, HttpResponse, type HttpHandler } from "msw";
import { describe, expect, it, vi } from "vitest";

import type { AuthUser } from "@/features/auth/types";
import { IdentityProfilePage } from "@/features/notifications/components/IdentityProfilePage";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers, MOCK_EMAIL_CHANGE_TOKEN } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { leaderTestSession, renderApp } from "@/test/render";

function setup(account: Partial<AuthUser> = {}, ...overrides: HttpHandler[]) {
  vi.stubEnv("VITE_REAL_SERVICES", "auth");
  const repository = createMemoryRepository("default");
  const user = { ...leaderTestSession.user, ...account };
  repository.db.authUsersById[user.id] = user;
  server.use(...overrides, ...createAuthHandlers("default", repository));
  return renderApp(<IdentityProfilePage />, { route: "/settings/profile", session: { ...leaderTestSession, user } });
}

async function requestChange(user: UserEvent, email: string, password?: string) {
  await user.type(await screen.findByLabelText("Email mới"), email);
  if (password !== undefined) {
    await user.type(screen.getByLabelText("Mật khẩu hiện tại"), password);
  }
  await user.click(screen.getByRole("button", { name: "Gửi yêu cầu đổi email" }));
}

describe("IdentityEmailChangeSection", () => {
  it("sends the new address with the current password, then asks for the emailed token", async () => {
    let requestBody: unknown;
    const user = userEvent.setup();
    setup(
      {},
      http.post("/api/auth/users/me/email-change/request", async ({ request }) => {
        requestBody = await request.json();
        return HttpResponse.json({
          success: true,
          message: "OK",
          data: { new_email: "moi@utask.test", expires_in: 1800 },
          meta: null,
          error: null,
        });
      }),
    );

    await requestChange(user, " moi@utask.test ", "demo1234");

    expect(await screen.findByText(/Đã gửi hướng dẫn xác minh tới moi@utask.test/)).toBeInTheDocument();
    expect(requestBody).toEqual({ new_email: "moi@utask.test", current_password: "demo1234" });
  });

  it("rejects a token that does not match the pending request", async () => {
    const user = userEvent.setup();
    setup();

    await requestChange(user, "moi@utask.test", "demo1234");
    await user.type(await screen.findByLabelText("Mã xác minh"), "0123456789abcdef");
    await user.click(screen.getByRole("button", { name: "Xác nhận đổi email" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Mã xác minh không hợp lệ hoặc đã được dùng.");
    expect(screen.getByLabelText("Email")).toHaveValue("leader@utask.test");
  });

  it("applies the confirmed email to the profile", async () => {
    const user = userEvent.setup();
    setup();

    await requestChange(user, "moi@utask.test", "demo1234");
    await user.type(await screen.findByLabelText("Mã xác minh"), MOCK_EMAIL_CHANGE_TOKEN);
    await user.click(screen.getByRole("button", { name: "Xác nhận đổi email" }));

    expect(await screen.findByText("Đã đổi email thành moi@utask.test")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveValue("moi@utask.test");
    expect(screen.getByLabelText("Email mới")).toBeInTheDocument();
  });

  it("shows a wrong current password without leaving the first step", async () => {
    const user = userEvent.setup();
    setup();

    await requestChange(user, "moi@utask.test", "wrong");

    expect(await screen.findByRole("alert")).toHaveTextContent("Mật khẩu hiện tại không đúng.");
    expect(screen.queryByLabelText("Mã xác minh")).not.toBeInTheDocument();
  });

  it("shows an email already in use under the field", async () => {
    const user = userEvent.setup();
    setup();

    await requestChange(user, "member@utask.test", "demo1234");

    expect(await screen.findByText("Địa chỉ email này đã được sử dụng bởi tài khoản khác.")).toBeInTheDocument();
  });

  it("asks for no password when the account has none", async () => {
    let requestBody: unknown;
    const user = userEvent.setup();
    setup(
      { has_usable_password: false, linked_providers: ["google"] },
      http.post("/api/auth/users/me/email-change/request", async ({ request }) => {
        requestBody = await request.json();
        return HttpResponse.json({
          success: true,
          message: "OK",
          data: { new_email: "moi@utask.test", expires_in: 1800 },
          meta: null,
          error: null,
        });
      }),
    );

    await requestChange(user, "moi@utask.test");

    expect(await screen.findByLabelText("Mã xác minh")).toBeInTheDocument();
    expect(requestBody).toEqual({ new_email: "moi@utask.test" });
  });

  it("explains an expired token and lets the user start over", async () => {
    const user = userEvent.setup();
    setup(
      {},
      http.post("/api/auth/users/me/email-change/confirm", () =>
        HttpResponse.json(
          {
            success: false,
            message: "x",
            data: null,
            meta: null,
            error: { code: "EMAIL_CHANGE_TOKEN_EXPIRED", details: [] },
          },
          { status: 400 },
        )),
    );

    await requestChange(user, "moi@utask.test", "demo1234");
    await user.type(await screen.findByLabelText("Mã xác minh"), "0123456789abcdef");
    await user.click(screen.getByRole("button", { name: "Xác nhận đổi email" }));

    expect(await screen.findByText("Mã xác minh đã hết hạn. Hãy gửi yêu cầu đổi email mới.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Hủy" }));
    expect(await screen.findByLabelText("Email mới")).toBeInTheDocument();
  });
});
