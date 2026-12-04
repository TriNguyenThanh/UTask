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
