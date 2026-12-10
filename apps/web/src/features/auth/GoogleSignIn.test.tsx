import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LoginForm } from "@/features/auth/components/LoginForm";
import { GOOGLE_CALLBACK_PATH } from "@/features/auth/googleOAuth";
import { Component as GoogleCallbackRoute } from "@/features/auth/routes/GoogleCallbackRoute";
import { buildMockAuthUser } from "@/mocks/data/authUsers";
import { MOCK_GOOGLE_CODE, MOCK_GOOGLE_STATE } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import { renderApp } from "@/test/render";

const REAL_LOCATION = window.location;
const RETURN_TO_KEY = "utask.googleReturnTo";

function stubLocationAssign() {
  const assign = vi.fn();
  Object.defineProperty(window, "location", {
    configurable: true,
    value: { ...REAL_LOCATION, origin: "http://localhost", assign },
  });
  return assign;
}

afterEach(() => {
  Object.defineProperty(window, "location", { configurable: true, value: REAL_LOCATION });
  sessionStorage.clear();
});

function failure(status: number, code: string) {
  return HttpResponse.json(
    { success: false, message: "x", data: null, meta: null, error: { code, details: [] } },
    { status },
  );
}

describe("LoginForm — tiếp tục với Google", () => {
  it("asks the server for the Google address with the app's own callback and goes there", async () => {
    const assign = stubLocationAssign();
    let body: unknown;
    server.use(
      http.post("/api/auth/oauth/google/start", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({
          success: true,
          message: "OK",
          data: { authorization_url: "https://accounts.google.test/auth?x=1", expires_in: 600 },
          meta: null,
          error: null,
        });
      }),
    );
    const user = userEvent.setup();
    renderApp(<LoginForm />, { route: "/login", session: null });

    await user.click(await screen.findByRole("button", { name: /Tiếp tục với Google/ }));

    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://accounts.google.test/auth?x=1"));
    expect(body).toEqual({ redirect_uri: `http://localhost${GOOGLE_CALLBACK_PATH}` });
  });

  it("remembers a safe returnTo across the trip to Google and drops an unsafe one", async () => {
    stubLocationAssign();
    server.use(
      http.post("/api/auth/oauth/google/start", () =>
        HttpResponse.json({
          success: true,
          message: "OK",
          data: { authorization_url: "https://accounts.google.test/auth?x=1", expires_in: 600 },
          meta: null,
          error: null,
        }),
      ),
    );
    const user = userEvent.setup();
    const view = renderApp(<LoginForm />, {
      route: "/login",
      session: null,
      routes: [{ path: "/login", element: <LoginForm /> }],
    });
    await act(async () => {
      await view.router.navigate("/login", { state: { returnTo: "/courses" } });
    });

    await user.click(await screen.findByRole("button", { name: /Tiếp tục với Google/ }));

    await waitFor(() => expect(sessionStorage.getItem(RETURN_TO_KEY)).toBe("/courses"));
  });

  it("tells the user Google sign-in is not enabled when the server has it off", async () => {
    const assign = stubLocationAssign();
    server.use(http.post("/api/auth/oauth/google/start", () => failure(404, "RESOURCE_NOT_FOUND")));
    const user = userEvent.setup();
    renderApp(<LoginForm />, { route: "/login", session: null });

    await user.click(await screen.findByRole("button", { name: /Tiếp tục với Google/ }));

    expect(await screen.findByText("Đăng nhập bằng Google hiện chưa được bật.")).toBeInTheDocument();
    expect(assign).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: /Tiếp tục với Google/ })).toBeEnabled();
  });
});

describe("GoogleCallbackRoute", () => {
  function renderCallback(query: string) {
    return renderApp(<div />, {
      route: `${GOOGLE_CALLBACK_PATH}${query}`,
      session: null,
      routes: [
        { path: GOOGLE_CALLBACK_PATH, element: <GoogleCallbackRoute /> },
        { path: "/login", element: <div>Trang đăng nhập</div> },
        { path: "*", element: <div>Đã vào ứng dụng</div> },
      ],
    });
  }

  const validQuery = `?code=${MOCK_GOOGLE_CODE}&state=${MOCK_GOOGLE_STATE}`;

  it("exchanges the code once, signs in, and goes to the remembered page", async () => {
    let calls = 0;
    let body: unknown;
    server.use(
      http.post("/api/auth/oauth/google", async ({ request }) => {
        calls += 1;
        body = await request.json();
        return HttpResponse.json({
          success: true,
          message: "OK",
          data: {
            access: "mock-access:x:y",
            refresh: "",
            user: buildMockAuthUser({ id: "x", email: "x@utask.test", display_name: "Người Dùng", roles: ["STUDENT"] }),
          },
          meta: null,
          error: null,
        });
      }),
    );
    sessionStorage.setItem(RETURN_TO_KEY, "/courses");
    const { router } = renderCallback(validQuery);

    await waitFor(() => expect(router.state.location.pathname).toBe("/courses"));
    expect(calls).toBe(1);
    expect(body).toEqual({
      code: MOCK_GOOGLE_CODE,
      state: MOCK_GOOGLE_STATE,
      redirect_uri: `${window.location.origin}${GOOGLE_CALLBACK_PATH}`,
    });
    expect(sessionStorage.getItem(RETURN_TO_KEY)).toBeNull();
  });

  it("does not call the server when Google reports the user declined", async () => {
    let calls = 0;
    server.use(http.post("/api/auth/oauth/google", () => {
      calls += 1;
      return failure(500, "UNEXPECTED");
    }));
    renderCallback("?error=access_denied");

    expect(
      await screen.findByText("Bạn đã hủy đăng nhập bằng Google hoặc Google không cho phép đăng nhập."),
    ).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  it("fails clearly when the redirect carries no code", async () => {
    renderCallback("");

    expect(await screen.findByText("Không thể đăng nhập bằng Google. Hãy thử lại.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Quay lại đăng nhập" })).toHaveAttribute("href", "/login");
  });

  it("explains a rejected exchange and forgets the remembered page", async () => {
    server.use(http.post("/api/auth/oauth/google", () => failure(400, "OAUTH_AUTHENTICATION_FAILED")));
    sessionStorage.setItem(RETURN_TO_KEY, "/courses");
    renderCallback(validQuery);

    expect(await screen.findByText("Không xác minh được tài khoản Google. Hãy thử đăng nhập lại.")).toBeInTheDocument();
    expect(sessionStorage.getItem(RETURN_TO_KEY)).toBeNull();
  });

  it("explains a locked account", async () => {
    server.use(http.post("/api/auth/oauth/google", () => failure(403, "ACCOUNT_SUSPENDED")));
    renderCallback(validQuery);

    expect(await screen.findByText("Tài khoản đã bị khóa. Liên hệ quản trị viên.")).toBeInTheDocument();
  });
});
