import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { afterAll, afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider, useAuth } from "@/features/auth/AuthProvider";
import { subscribeSession, type SessionEvent } from "@/features/auth/sessionEvents";
import type { AuthSession } from "@/features/auth/types";
import { createTestQueryClient } from "@/lib/query/client";
import { LEADER_ID } from "@/mocks/data/database";
import { server } from "@/mocks/server";
import { leaderTestSession } from "@/test/render";

function setup(initialSession: AuthSession | null = null) {
  const queryClient = createTestQueryClient();
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>
      <AuthProvider initialSession={initialSession}>{children}</AuthProvider>
    </QueryClientProvider>
  );
  return renderHook(() => useAuth(), { wrapper });
}

const events: SessionEvent[] = [];
const unsubscribe = subscribeSession((event) => events.push(event));
afterEach(() => {
  events.length = 0;
});
afterAll(unsubscribe);

function envelope<T>(data: T) {
  return HttpResponse.json({ success: true, message: "OK", data, meta: null, error: null });
}

function clearCsrfCookie() {
  document.cookie = "csrftoken=; Max-Age=0; Path=/";
}
afterEach(clearCsrfCookie);

describe("AuthProvider.login", () => {
  it("stores the user and access token and publishes the session", async () => {
    const { result } = setup();
    await waitFor(() => expect(result.current.status).toBe("anonymous"));

    await act(async () => {
      await result.current.login({ email: "leader@utask.test", password: "demo1234" });
    });

    expect(result.current.status).toBe("authenticated");
    expect(result.current.user?.id).toBe(LEADER_ID);
    expect(result.current.user?.roles).toEqual(["STUDENT"]);
    expect(result.current.accessToken).toMatch(/^mock-access:/);
    expect(events.at(-1)?.accessToken).toBe(result.current.accessToken);
  });

  it("sends the device name and keeps the user anonymous on bad credentials", async () => {
    let body: { device_name?: string } = {};
    server.use(
      http.post("/api/auth/login", async ({ request }) => {
        body = await request.json() as typeof body;
        return HttpResponse.json(
          { success: false, message: "x", data: null, error: { code: "INVALID_CREDENTIALS", details: [] } },
          { status: 401 },
        );
      }),
    );
    const { result } = setup();

    await act(async () => {
      await expect(result.current.login({ email: "a@b.vn", password: "x" })).rejects.toMatchObject({
        code: "INVALID_CREDENTIALS",
      });
    });

    expect(body.device_name).toEqual(expect.any(String));
    expect(result.current.status).toBe("anonymous");
    expect(result.current.user).toBeNull();
  });
});

function logoutError(status: number, code: string) {
  return HttpResponse.json(
    { success: false, message: "x", data: null, error: { code, details: [] } },
    { status },
  );
}

async function signOutOnce(session: AuthSession) {
  const { result } = setup(session);
  let outcome: { revoked: boolean } | undefined;
  await act(async () => {
    outcome = await result.current.logout();
  });
  return { result, outcome };
}

describe("AuthProvider.logout", () => {
  it("sends one CSRF-protected logout request and clears local state", async () => {
    document.cookie = "csrftoken=cold-token; Path=/";
    const csrfHeaders: (string | null)[] = [];
    server.use(
      http.post("/api/auth/logout", ({ request }) => {
        csrfHeaders.push(request.headers.get("X-CSRFToken"));
        return envelope(null);
      }),
    );

    const { result, outcome } = await signOutOnce(leaderTestSession);

    expect(outcome).toEqual({ revoked: true });
    expect(csrfHeaders).toEqual(["cold-token"]);
    expect(result.current.status).toBe("anonymous");
    expect(result.current.accessToken).toBeNull();
    expect(events.at(-1)).toBeNull();
  });

  it("refreshes the access token once and retries when the first logout is 401", async () => {
    document.cookie = "csrftoken=t; Path=/";
    const calls: string[] = [];
    server.use(
      http.post("/api/auth/logout", () => {
        calls.push("logout");
        return calls.filter((call) => call === "logout").length === 1
          ? logoutError(401, "TOKEN_EXPIRED")
          : envelope(null);
      }),
      http.post("/api/auth/refresh", () => {
        calls.push("refresh");
        return envelope({ access: "mock-access:fresh", access_expiration: "2099-01-01T00:00:00Z" });
      }),
    );

    const { result, outcome } = await signOutOnce(leaderTestSession);

    expect(calls).toEqual(["logout", "refresh", "logout"]);
    expect(outcome).toEqual({ revoked: true });
    expect(result.current.status).toBe("anonymous");
  });

  it("treats 401 TOKEN_REVOKED as revoked without refreshing", async () => {
    document.cookie = "csrftoken=t; Path=/";
    let refreshed = false;
    server.use(
      http.post("/api/auth/logout", () => logoutError(401, "TOKEN_REVOKED")),
      http.post("/api/auth/refresh", () => {
        refreshed = true;
        return envelope({ access: "x", access_expiration: "2099-01-01T00:00:00Z" });
      }),
    );

    const { result, outcome } = await signOutOnce(leaderTestSession);

    expect(outcome).toEqual({ revoked: true });
    expect(refreshed).toBe(false);
    expect(result.current.status).toBe("anonymous");
  });

  it("reports revoked:false on 403 but still clears local state", async () => {
    document.cookie = "csrftoken=t; Path=/";
    server.use(http.post("/api/auth/logout", () => logoutError(403, "CSRF_FAILED")));

    const { result, outcome } = await signOutOnce(leaderTestSession);

    expect(outcome).toEqual({ revoked: false });
    expect(result.current.status).toBe("anonymous");
    expect(result.current.user).toBeNull();
  });

  it("reports revoked:false on a network failure but still clears local state", async () => {
    document.cookie = "csrftoken=t; Path=/";
    server.use(http.post("/api/auth/logout", () => HttpResponse.error()));

    const { result, outcome } = await signOutOnce(leaderTestSession);

    expect(outcome).toEqual({ revoked: false });
    expect(result.current.status).toBe("anonymous");
    expect(result.current.user).toBeNull();
  });
});

function fakeJwt(expSeconds: number): string {
  const encode = (value: unknown) => btoa(JSON.stringify(value)).replace(/=+$/, "");
  return `${encode({ alg: "none" })}.${encode({ exp: expSeconds })}.sig`;
}

describe("AuthProvider session restore", () => {
  it("restores the session from the refresh cookie after a reload", async () => {
    const first = setup();
    await waitFor(() => expect(first.result.current.status).toBe("anonymous"));
    await act(async () => {
      await first.result.current.login({ email: "leader@utask.test", password: "demo1234" });
    });
    first.unmount();

    const second = setup();
    expect(second.result.current.status).toBe("restoring");
    await waitFor(() => expect(second.result.current.status).toBe("authenticated"));
    expect(second.result.current.user?.id).toBe(LEADER_ID);
  });

  it("falls back to anonymous when there is no valid refresh cookie", async () => {
    server.use(
      http.post("/api/auth/refresh", () =>
        HttpResponse.json(
          { success: false, message: "x", data: null, error: { code: "INVALID_TOKEN", details: [] } },
          { status: 401 },
        )),
    );
    const { result } = setup();
    expect(result.current.status).toBe("restoring");
    await waitFor(() => expect(result.current.status).toBe("anonymous"));
    expect(result.current.user).toBeNull();
  });

  it("falls back to anonymous when the server is down", async () => {
    server.use(http.post("/api/auth/refresh", () => HttpResponse.error()));
    const { result } = setup();
    await waitFor(() => expect(result.current.status).toBe("anonymous"));
  });
});

describe("AuthProvider.refreshAccessToken", () => {
  it("shares one request between concurrent callers and swaps the token", async () => {
    let calls = 0;
    server.use(
      http.post("/api/auth/refresh", async () => {
        calls += 1;
        await new Promise((resolve) => setTimeout(resolve, 20));
        return envelope({ access: "mock-access:fresh", access_expiration: "" });
      }),
    );
    const { result } = setup(leaderTestSession);

    let tokens: (string | null)[] = [];
    await act(async () => {
      tokens = await Promise.all([result.current.refreshAccessToken(), result.current.refreshAccessToken()]);
    });

    expect(calls).toBe(1);
    expect(tokens).toEqual(["mock-access:fresh", "mock-access:fresh"]);
    expect(result.current.accessToken).toBe("mock-access:fresh");
    expect(result.current.user?.id).toBe(LEADER_ID);
    expect(events.at(-1)?.accessToken).toBe("mock-access:fresh");
  });

  it("reuses the current token when another request already refreshed", async () => {
    let calls = 0;
    server.use(http.post("/api/auth/refresh", () => {
      calls += 1;
      return envelope({ access: "x", access_expiration: "" });
    }));
    const { result } = setup(leaderTestSession);

    let token: string | null = null;
    await act(async () => {
      token = await result.current.refreshAccessToken("some-older-token");
    });

    expect(token).toBe(leaderTestSession.accessToken);
    expect(calls).toBe(0);
  });

  it("returns null on 401 and throws on server errors", async () => {
    server.use(http.post("/api/auth/refresh", () =>
      HttpResponse.json({ success: false, message: "x", data: null, error: { code: "INVALID_TOKEN", details: [] } }, { status: 401 })));
    const { result } = setup(leaderTestSession);
    await act(async () => {
      expect(await result.current.refreshAccessToken()).toBeNull();
    });

    server.use(http.post("/api/auth/refresh", () => HttpResponse.json({}, { status: 503 })));
    await act(async () => {
      await expect(result.current.refreshAccessToken()).rejects.toMatchObject({ status: 503 });
    });
  });
});

describe("AuthProvider refresh timer", () => {
  it("refreshes shortly before the access token expires", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      let calls = 0;
      server.use(http.post("/api/auth/refresh", () => {
        calls += 1;
        return envelope({ access: "mock-access:renewed", access_expiration: "" });
      }));
      const nowSeconds = Math.floor(Date.now() / 1000);
      const session = { ...leaderTestSession, accessToken: fakeJwt(nowSeconds + 15 * 60) };
      const { result } = setup(session);

      await act(async () => {
        await vi.advanceTimersByTimeAsync(13 * 60 * 1000);
      });
      expect(calls).toBe(0);

      await act(async () => {
        await vi.advanceTimersByTimeAsync(2 * 60 * 1000);
      });
      await waitFor(() => expect(result.current.accessToken).toBe("mock-access:renewed"));
      expect(calls).toBe(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("signs out when the timer refresh finds the session gone", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      server.use(http.post("/api/auth/refresh", () =>
        HttpResponse.json({ success: false, message: "x", data: null, error: { code: "INVALID_TOKEN", details: [] } }, { status: 401 })));
      const session = { ...leaderTestSession, accessToken: fakeJwt(Math.floor(Date.now() / 1000) + 90) };
      const { result } = setup(session);

      await act(async () => {
        await vi.advanceTimersByTimeAsync(40_000);
      });
      await waitFor(() => expect(result.current.status).toBe("anonymous"));
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("AuthProvider.logoutAll", () => {
  it("returns the revoked count and clears local state", async () => {
    server.use(http.post("/api/auth/logout-all", () => envelope({ revoked_sessions_count: 3 })));
    const { result } = setup(leaderTestSession);

    let count = 0;
    await act(async () => {
      count = await result.current.logoutAll();
    });

    expect(count).toBe(3);
    expect(result.current.status).toBe("anonymous");
    expect(events.at(-1)).toBeNull();
  });

  it("still clears local state when the server call fails", async () => {
    server.use(http.post("/api/auth/logout-all", () => HttpResponse.error()));
    const { result } = setup(leaderTestSession);

    await act(async () => {
      await expect(result.current.logoutAll()).rejects.toMatchObject({ status: 0 });
    });

    expect(result.current.status).toBe("anonymous");
  });
});

describe("AuthProvider.signedOut", () => {
  it("is true after the user signs out, and false again after the next login", async () => {
    server.use(http.post("/api/auth/logout", () => envelope(null)));
    const { result } = setup(leaderTestSession);
    expect(result.current.signedOut).toBe(false);

    await act(async () => {
      await result.current.logout();
    });
    expect(result.current.signedOut).toBe(true);

    await act(async () => {
      await result.current.login({ email: "leader@utask.test", password: "demo1234" });
    });
    expect(result.current.status).toBe("authenticated");
    expect(result.current.signedOut).toBe(false);
  });

  it("is also true after signing out of every device", async () => {
    server.use(http.post("/api/auth/logout-all", () => envelope({ revoked_sessions_count: 1 })));
    const { result } = setup(leaderTestSession);

    await act(async () => {
      await result.current.logoutAll();
    });
    expect(result.current.signedOut).toBe(true);
  });

  it("stays false when the session ends by itself (expired), so the page can be restored after login", async () => {
    const { result } = setup(leaderTestSession);

    act(() => result.current.handleUnauthorized());

    expect(result.current.status).toBe("anonymous");
    expect(result.current.signedOut).toBe(false);
  });
});

describe("AuthProvider chat privacy", () => {
  it("clears tab conversations on expiry even when a project panel is not mounted", () => {
    sessionStorage.setItem("utask.agent-chat.user.project", "private conversation");
    sessionStorage.setItem("unrelated-tab-value", "keep");
    const { result } = setup(leaderTestSession);
    act(() => result.current.handleUnauthorized());
    expect(sessionStorage.getItem("utask.agent-chat.user.project")).toBeNull();
    expect(sessionStorage.getItem("unrelated-tab-value")).toBe("keep");
    sessionStorage.removeItem("unrelated-tab-value");
  });
});
