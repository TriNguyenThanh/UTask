import { screen, waitFor, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { http, HttpResponse, type HttpHandler } from "msw";
import { describe, expect, it, vi } from "vitest";

import type { AuthUser } from "@/features/auth/types";
import { LoginForm } from "@/features/auth/components/LoginForm";
import {
  ACCOUNT_DELETED_NOTICE,
  PASSWORD_SET_NOTICE,
} from "@/features/notifications/components/IdentityAccountSections";
import { IdentitySecurityPage } from "@/features/notifications/components/IdentitySecurityPage";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { leaderTestSession, renderApp } from "@/test/render";

function sessionsEmpty() {
  return http.get("/api/auth/sessions", () =>
    HttpResponse.json({ success: true, message: "OK", data: [], meta: null, error: null }),
  );
}

/** Dựng trang Bảo mật cho tài khoản `account`; hồ sơ phía mock và phiên trình duyệt dùng cùng dữ liệu. */
function setup(account: Partial<AuthUser>, ...overrides: HttpHandler[]) {
  vi.stubEnv("VITE_REAL_SERVICES", "auth");
  const repository = createMemoryRepository("default");
  const user = { ...leaderTestSession.user, ...account };
  repository.db.authUsersById[user.id] = user;
  server.use(sessionsEmpty(), ...overrides, ...createAuthHandlers("default", repository));
  return renderApp(<div />, {
    route: "/settings/security",
    session: { ...leaderTestSession, user },
    routes: [
      { path: "/settings/security", element: <IdentitySecurityPage /> },
      { path: "/login", element: <LoginForm /> },
    ],
  });
}

const googleOnly: Partial<AuthUser> = { has_usable_password: false, linked_providers: ["google"] };

describe("IdentitySecurityPage — đặt mật khẩu cho tài khoản Google", () => {
  it("offers setting a password instead of changing one when the account has none", async () => {
    setup(googleOnly);

    expect(await screen.findByRole("heading", { name: "Đặt mật khẩu" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Mật khẩu hiện tại")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cập nhật mật khẩu" })).not.toBeInTheDocument();
  });

  it("keeps the change-password form for accounts that already have a password", async () => {
    setup({});

    expect(await screen.findByLabelText("Mật khẩu hiện tại")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Đặt mật khẩu" })).not.toBeInTheDocument();
  });

  it("signs out and lands on /login with a notice, because the server revokes every session", async () => {
    const user = userEvent.setup();
    const { router } = setup(googleOnly);

    await user.type(await screen.findByLabelText("Mật khẩu mới"), "Newpass#2026");
    await user.type(screen.getByLabelText("Xác nhận mật khẩu mới"), "Newpass#2026");
    await user.click(screen.getByRole("button", { name: "Đặt mật khẩu" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(await screen.findByText(PASSWORD_SET_NOTICE)).toBeInTheDocument();
  });

  it("blocks submit when the confirmation does not match", async () => {
    const user = userEvent.setup();
    setup(googleOnly);

    await user.type(await screen.findByLabelText("Mật khẩu mới"), "Newpass#2026");
    await user.type(screen.getByLabelText("Xác nhận mật khẩu mới"), "Other");

    expect(screen.getByText("Xác nhận mật khẩu không khớp.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Đặt mật khẩu" })).toBeDisabled();
  });
});

describe("IdentitySecurityPage — liên kết Google", () => {
  it("hides the section when Google is not linked", async () => {
    setup({});

    await screen.findByLabelText("Mật khẩu hiện tại");
    expect(screen.queryByText("Tài khoản liên kết")).not.toBeInTheDocument();
  });

  it("will not unlink Google while it is the only way to sign in", async () => {
    setup(googleOnly);

    expect(await screen.findByText("Hãy đặt mật khẩu trước khi hủy liên kết Google.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hủy liên kết Google" })).toBeDisabled();
  });

  it("unlinks Google once a password exists and removes the section", async () => {
    const user = userEvent.setup();
    setup({ linked_providers: ["google"] });

    await user.click(await screen.findByRole("button", { name: "Hủy liên kết Google" }));

    expect(await screen.findByText("Đã hủy liên kết Google.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Tài khoản liên kết")).not.toBeInTheDocument());
  });

  it("explains a refusal from the server in plain Vietnamese", async () => {
    const user = userEvent.setup();
    setup(
      { linked_providers: ["google"] },
      http.delete("/api/auth/oauth/google", () =>
        HttpResponse.json(
          {
            success: false,
            message: "CANNOT_UNLINK",
            data: null,
            meta: null,
            error: { code: "CANNOT_UNLINK_ONLY_AUTH_METHOD", details: [] },
          },
          { status: 400 },
        )),
    );

    await user.click(await screen.findByRole("button", { name: "Hủy liên kết Google" }));

    expect(
      await screen.findByText("Không thể hủy liên kết Google. Hãy đặt mật khẩu cho tài khoản trước, rồi thử lại."),
    ).toBeInTheDocument();
  });
});

describe("IdentitySecurityPage — vô hiệu hóa tài khoản", () => {
  async function openDialog(user: UserEvent) {
    await user.click(await screen.findByRole("button", { name: "Vô hiệu hóa tài khoản" }));
    return screen.findByRole("dialog");
  }

  it("requires the current password and keeps the dialog open when it is wrong", async () => {
    const user = userEvent.setup();
    const { router } = setup({});

    const dialog = await openDialog(user);
    expect(within(dialog).getByRole("button", { name: "Vô hiệu hóa tài khoản" })).toBeDisabled();
    await user.type(within(dialog).getByLabelText("Mật khẩu hiện tại"), "wrong");
    await user.click(within(dialog).getByRole("button", { name: "Vô hiệu hóa tài khoản" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Mật khẩu hiện tại không đúng.");
    expect(router.state.location.pathname).toBe("/settings/security");
  });

  it("sends the password and reason, then ends the session with a notice", async () => {
    let body: unknown;
    const user = userEvent.setup();
    const { router } = setup(
      {},
      http.delete("/api/auth/users/me", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({
          success: true,
          message: "OK",
          data: { user_id: "x", account_status: "DELETED", deleted_at: null },
          meta: null,
          error: null,
        });
      }),
    );

    const dialog = await openDialog(user);
    await user.type(within(dialog).getByLabelText("Mật khẩu hiện tại"), "demo1234");
    await user.type(within(dialog).getByLabelText("Lý do (không bắt buộc)"), "  Không dùng nữa ");
    await user.click(within(dialog).getByRole("button", { name: "Vô hiệu hóa tài khoản" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(await screen.findByText(ACCOUNT_DELETED_NOTICE)).toBeInTheDocument();
    expect(body).toEqual({ current_password: "demo1234", reason: "Không dùng nữa" });
  });

  it("asks for no password when the account has none", async () => {
    let body: unknown;
    const user = userEvent.setup();
    const { router } = setup(
      googleOnly,
      http.delete("/api/auth/users/me", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({
          success: true,
          message: "OK",
          data: { user_id: "x", account_status: "DELETED", deleted_at: null },
          meta: null,
          error: null,
        });
      }),
    );

    const dialog = await openDialog(user);
    expect(within(dialog).queryByLabelText("Mật khẩu hiện tại")).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Vô hiệu hóa tài khoản" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(body).toEqual({});
  });

  it("closes without calling the server when cancelled", async () => {
    const user = userEvent.setup();
    const { router } = setup({});

    const dialog = await openDialog(user);
    await user.click(within(dialog).getByRole("button", { name: "Hủy" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(router.state.location.pathname).toBe("/settings/security");
  });
});
