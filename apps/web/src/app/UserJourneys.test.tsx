import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderAppRoutes } from "@/test/render";

async function signIn(email: string, password = "demo1234") {
  const user = userEvent.setup();
  const { router } = renderAppRoutes("/login", null);
  await user.type(await screen.findByLabelText("Email trường học"), email);
  await user.type(screen.getByLabelText("Mật khẩu"), password);
  await user.click(screen.getByRole("button", { name: "Đăng nhập" }));
  return { user, router };
}

const WAIT = { timeout: 8000 };

describe("user journeys through the whole app (mock API)", () => {
  it("student: signs in to the workbench, then opens a project board", async () => {
    const { user, router } = await signIn("leader@utask.test");
    expect(await screen.findByRole("heading", { name: "Bàn làm việc của tôi" }, WAIT)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/my-work");

    await user.click((await screen.findAllByRole("link", { name: "Vào Board" }, WAIT))[0]);
    await waitFor(() => expect(router.state.location.pathname).toMatch(/^\/projects\/[^/]+\/board$/), WAIT);
    expect(await screen.findByRole("heading", { level: 1 }, WAIT)).toBeInTheDocument();
  }, 30_000);

  it("teacher: signs in to the teaching workbench with the assigned classes", async () => {
    const { router } = await signIn("teacher@utask.test");
    expect(await screen.findByRole("heading", { name: "Bàn làm việc giảng viên" }, WAIT)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/teacher");
    expect((await screen.findAllByText(/SE330 • Lớp 1/, undefined, WAIT)).length).toBeGreaterThan(0);
  }, 30_000);

  it("admin: signs in to the user directory and opens a user", async () => {
    const { user, router } = await signIn("admin@utask.test");
    expect(await screen.findByRole("heading", { name: "Quản lý người dùng" }, WAIT)).toBeInTheDocument();
    await user.click((await screen.findAllByRole("link", { name: "Chi tiết" }, WAIT))[0]);
    await waitFor(() => expect(router.state.location.pathname).toMatch(/^\/admin\/users\/[^/]+$/), WAIT);
  }, 30_000);

  it("shows a plain Vietnamese message when the account is rejected", async () => {
    await signIn("leader@utask.test", "wrong-password");
    expect(await screen.findByText("Email hoặc mật khẩu không đúng.")).toBeInTheDocument();
  });
});

describe("user journeys with the mock layer off", () => {
  it("sends the visitor to the sign-in page and keeps protected data out of reach", async () => {
    vi.stubEnv("VITE_ENABLE_MOCKS", "false");
    const { router } = renderAppRoutes("/projects", null);
    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(within(document.body).queryByText("leader@utask.test")).not.toBeInTheDocument();
  });
});
