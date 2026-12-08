import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { server } from "@/mocks/server";
import {
  buildGitHubAccount,
  buildLinkedAccount,
  integrationHandlers,
  type IntegrationCall,
  type IntegrationFixture,
} from "@/test/integrationHandlers";
import { renderAppRoutes, studentTestSession } from "@/test/render";

function setup(fixture: IntegrationFixture) {
  vi.stubEnv("VITE_REAL_SERVICES", "auth,integrations");
  const calls: IntegrationCall[] = [];
  server.use(...integrationHandlers({ ...fixture, calls }), ...createAuthHandlers("default", createMemoryRepository("default")));
  return { calls, ...renderAppRoutes("/settings/integrations", studentTestSession) };
}

describe("Real GitHub account — /settings/integrations", () => {
  it("shows the linked account taken from Integration", async () => {
    setup({ account: buildLinkedAccount() });
    expect(await screen.findByText("@My-Login", undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /github\.com\/My-Login/ })).toHaveAttribute("href", "https://github.com/My-Login");
    expect(screen.queryByText(/môn học liên kết/)).not.toBeInTheDocument();
  });

  it("offers to connect when the account is not linked", async () => {
    setup({ account: buildGitHubAccount() });
    expect(await screen.findByText("Chưa kết nối GitHub", undefined, { timeout: 5000 })).toBeInTheDocument();
  });

  it("tells the user to reconnect when authorization has expired", async () => {
    setup({ account: buildLinkedAccount({ authorization_status: "REAUTH_REQUIRED" }) });
    expect(await screen.findByText("Token hết hạn", undefined, { timeout: 5000 })).toBeInTheDocument();
  });

  it("revokes the link and then shows the account as disconnected", async () => {
    const user = userEvent.setup();
    const { calls } = setup({ account: buildLinkedAccount() });
    await user.click(await screen.findByRole("button", { name: "Ngắt kết nối" }, { timeout: 5000 }));
    await user.click(within_dialog());
    await waitFor(() => expect(calls.some((call) => call.method === "DELETE")).toBe(true));
    expect(await screen.findByText("Chưa kết nối GitHub")).toBeInTheDocument();
  });

  it("shows a Vietnamese message, not the provider text, when Integration is unavailable", async () => {
    setup({ error: { status: 503, code: "PROVIDER_UNAVAILABLE", message: "GitHub App not configured" } });
    expect(await screen.findByRole("alert", undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByText(/GitHub App not configured/)).not.toBeInTheDocument();
  });
});

function within_dialog() {
  const dialog = screen.getByRole("dialog");
  return Array.from(dialog.querySelectorAll("button")).find((button) => button.textContent === "Ngắt kết nối") as HTMLElement;
}

const redirectToExternal = vi.hoisted(() => vi.fn());
vi.mock("@/lib/navigation/externalRedirect", () => ({ redirectToExternal }));

describe("Real GitHub linking — consent and callback", () => {
  it("starts consent and sends the browser to the GitHub address from Integration", async () => {
    const user = userEvent.setup();
    const { calls } = setup({ account: buildGitHubAccount() });
    await user.click(await screen.findByRole("button", { name: "Kết nối GitHub" }, { timeout: 5000 }));
    await waitFor(() => expect(redirectToExternal).toHaveBeenCalledWith(expect.stringMatching(/^https:\/\/github\.com\/login\/oauth\/authorize/)));
    expect(calls.map((call) => call.path)).toContain("/authorizations/start");
  });

  it("completes consent from the callback exactly once, then shows the linked account", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,integrations");
    const calls: IntegrationCall[] = [];
    server.use(...integrationHandlers({ account: buildGitHubAccount(), calls }), ...createAuthHandlers("default", createMemoryRepository("default")));
    renderAppRoutes("/settings/integrations/github/callback?code=abc&state=" + "s".repeat(24), studentTestSession);
    expect(await screen.findByText("@My-Login", undefined, { timeout: 5000 })).toBeInTheDocument();
    const completes = calls.filter((call) => call.path === "/authorizations/complete");
    expect(completes).toHaveLength(1);
    expect(completes[0].body).toEqual({ code: "abc", state: "s".repeat(24) });
  });

  it("explains a refusal on GitHub without calling Integration", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,integrations");
    const calls: IntegrationCall[] = [];
    server.use(...integrationHandlers({ calls }), ...createAuthHandlers("default", createMemoryRepository("default")));
    renderAppRoutes("/settings/integrations/github/callback?error=access_denied&state=x", studentTestSession);
    expect(await screen.findByText(/từ chối cấp quyền/, undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(calls.filter((call) => call.method === "POST")).toHaveLength(0);
  });

  it("shows a Vietnamese reason when the state has expired", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,integrations");
    server.use(
      ...integrationHandlers({ error: { status: 409, code: "STATE_EXPIRED", message: "state expired" } }),
      ...createAuthHandlers("default", createMemoryRepository("default")),
    );
    renderAppRoutes("/settings/integrations/github/callback?code=abc&state=" + "s".repeat(24), studentTestSession);
    expect(await screen.findByText(/không còn hiệu lực/, undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByText("state expired")).not.toBeInTheDocument();
  });

  it("completes an app installation from the callback with the returned id and action, once", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,integrations");
    sessionStorage.setItem("utask.github.return", "/settings/profile");
    const calls: IntegrationCall[] = [];
    server.use(...integrationHandlers({ calls }), ...createAuthHandlers("default", createMemoryRepository("default")));
    const { router } = renderAppRoutes(
      "/settings/integrations/github/callback?installation_id=900&setup_action=install&state=" + "s".repeat(24),
      studentTestSession,
    );
    await waitFor(() => expect(router.state.location.pathname).toBe("/settings/profile"), { timeout: 5000 });
    const completes = calls.filter((call) => call.path === "/installations/complete");
    expect(completes).toHaveLength(1);
    expect(completes[0].body).toEqual({ state: "s".repeat(24), installation_id: "900", setup_action: "install" });
    expect(calls.filter((call) => call.path === "/authorizations/complete")).toHaveLength(0);
  });

  it("rejects an installation callback with an unknown setup action without calling Integration", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,integrations");
    const calls: IntegrationCall[] = [];
    server.use(...integrationHandlers({ calls }), ...createAuthHandlers("default", createMemoryRepository("default")));
    renderAppRoutes("/settings/integrations/github/callback?installation_id=900&setup_action=weird&state=" + "s".repeat(24), studentTestSession);
    expect(await screen.findByText(/thiếu thông tin/, undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(calls.filter((call) => call.method === "POST")).toHaveLength(0);
  });

  it("tells the user GitHub did not grant permission when starting the link is refused", async () => {
    const user = userEvent.setup();
    redirectToExternal.mockClear();
    setup({ account: buildGitHubAccount(), writeError: { status: 403, code: "FORBIDDEN", message: "app permission missing" } });
    await user.click(await screen.findByRole("button", { name: "Kết nối GitHub" }, { timeout: 5000 }));
    expect(await screen.findByText(/GitHub chưa cấp quyền cần thiết/, undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByText("app permission missing")).not.toBeInTheDocument();
    expect(redirectToExternal).not.toHaveBeenCalled();
  });

  it("asks the user to wait when GitHub rate-limits the start of the link", async () => {
    const user = userEvent.setup();
    setup({ account: buildGitHubAccount(), writeError: { status: 429, code: "RATE_LIMITED", message: "slow down" } });
    await user.click(await screen.findByRole("button", { name: "Kết nối GitHub" }, { timeout: 5000 }));
    expect(await screen.findByText(/giới hạn số yêu cầu/, undefined, { timeout: 5000 })).toBeInTheDocument();
  });

  it("keeps the account linked and says why when revoking fails", async () => {
    const user = userEvent.setup();
    setup({ account: buildLinkedAccount(), writeError: { status: 503, code: "PROVIDER_UNAVAILABLE", message: "down" } });
    await user.click(await screen.findByRole("button", { name: "Ngắt kết nối" }, { timeout: 5000 }));
    await user.click(within_dialog());
    expect(await screen.findByText(/Chưa kết nối được tới GitHub lúc này/, undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText("@My-Login")).toBeInTheDocument();
  });

  it("tells the user the request waits for the organisation owner when the install is only requested", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,integrations");
    server.use(...integrationHandlers({}), ...createAuthHandlers("default", createMemoryRepository("default")));
    renderAppRoutes("/settings/integrations/github/callback?installation_id=900&setup_action=request&state=" + "s".repeat(24), studentTestSession);
    expect(await screen.findByText(/Chủ tổ chức GitHub cần duyệt/, undefined, { timeout: 5000 })).toBeInTheDocument();
  });

  it("sends the user back to the settings page when integrations is not enabled", async () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth");
    const calls: IntegrationCall[] = [];
    server.use(...integrationHandlers({ calls }), ...createAuthHandlers("default", createMemoryRepository("default")));
    const { router } = renderAppRoutes("/settings/integrations/github/callback?code=abc&state=" + "s".repeat(24), studentTestSession);
    await waitFor(() => expect(router.state.location.pathname).toBe("/settings/integrations"), { timeout: 5000 });
    expect(calls).toHaveLength(0);
  });
});
