/**
 * Tests for C2.6 (admin user management) and C2.7 (audit logs).
 * Uses MSW handlers and the real route table.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { defaultLandingPath } from "@/features/auth/utils";
import { buildMockAuthUser } from "@/mocks/data/authUsers";
import { ADMIN_ID, LEADER_ID } from "@/mocks/data/database";
import { server } from "@/mocks/server";
import { adminTestSession, leaderTestSession, renderAppRoutes, teacherTestSession } from "@/test/render";

afterEach(() => vi.restoreAllMocks());

// ─── C2.6: Admin user management ──────────────────────────────────────────

describe("Admin /admin/users route", () => {
  it("shows user list to SYSTEM_ADMIN", async () => {
    renderAppRoutes("/admin/users", adminTestSession);
    await waitFor(() => expect(screen.getByRole("table")).toBeInTheDocument());
    const rows = screen.getAllByRole("row");
    expect(rows.length).toBeGreaterThan(1);
  });

  it("shows Forbidden to Student", async () => {
    renderAppRoutes("/admin/users", leaderTestSession);
    await waitFor(() =>
      expect(screen.getByText(/không đủ quyền truy cập/i)).toBeInTheDocument(),
    );
  });

  it("shows Forbidden to Teacher", async () => {
    renderAppRoutes("/admin/users", teacherTestSession);
    await waitFor(() =>
      expect(screen.getByText(/không đủ quyền truy cập/i)).toBeInTheDocument(),
    );
  });

  it("admin sidebar entry visible for SYSTEM_ADMIN", async () => {
    renderAppRoutes("/admin/users", adminTestSession);
    await waitFor(() =>
      expect(screen.getByRole("link", { name: /quản trị/i })).toBeInTheDocument(),
    );
  });

  it("admin sidebar entry NOT visible for Student", async () => {
    renderAppRoutes("/my-work", leaderTestSession);
    // Wait for the sidebar nav to fully mount (Trang chủ nav link appears in the sidebar nav)
    await waitFor(() =>
      expect(screen.getByRole("link", { name: /^trang chủ$/i })).toBeInTheDocument(),
    );
    expect(screen.queryByRole("link", { name: /quản trị/i })).toBeNull();
  });

  it("filters by search query", async () => {
    const user = userEvent.setup();
    renderAppRoutes("/admin/users", adminTestSession);
    await waitFor(() => expect(screen.getByRole("table")).toBeInTheDocument());
    const searchInput = screen.getByPlaceholderText(/tìm theo tên/i);
    await user.type(searchInput, "admin");
    await waitFor(() => {
      const rows = screen.getAllByRole("row");
      expect(rows.length).toBeGreaterThanOrEqual(2);
    });
  });

  it("'Tạo người dùng' button opens create dialog", async () => {
    const user = userEvent.setup();
    renderAppRoutes("/admin/users", adminTestSession);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /tạo người dùng/i })).toBeInTheDocument(),
    );
    await user.click(screen.getByRole("button", { name: /tạo người dùng/i }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
  });
});

describe("Admin /admin/users/:userId detail route", () => {
  it("shows user detail for SYSTEM_ADMIN", async () => {
    renderAppRoutes(`/admin/users/${ADMIN_ID}`, adminTestSession);
    // Wait for the page-specific "Thông tin tài khoản" section heading (not in sidebar)
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: /thông tin tài khoản/i })).toBeInTheDocument(),
    );
    expect(screen.getByRole("link", { name: /xem nhật ký/i })).toBeInTheDocument();
  });

  it("shows Forbidden for Student on detail route", async () => {
    renderAppRoutes("/admin/users/some-id", leaderTestSession);
    await waitFor(() =>
      expect(screen.getByText(/không đủ quyền truy cập/i)).toBeInTheDocument(),
    );
  });

  it("'Tạm khóa' button triggers confirm dialog then cancels", async () => {
    const user = userEvent.setup();
    renderAppRoutes(`/admin/users/${ADMIN_ID}`, adminTestSession);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /tạm khóa/i })).toBeInTheDocument(),
    );
    await user.click(screen.getByRole("button", { name: /tạm khóa/i }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/tạm khóa tài khoản/i)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: /hủy/i }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("'Thêm vai trò' triggers confirm dialog", async () => {
    const user = userEvent.setup();
    renderAppRoutes(`/admin/users/${LEADER_ID}`, adminTestSession);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /thêm vai trò/i })).toBeInTheDocument(),
    );
    await user.click(screen.getByRole("button", { name: /thêm vai trò/i }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: /thêm vai trò/i })).toBeInTheDocument();
  });

  it("'Thu hồi tất cả' in sessions panel triggers confirm", async () => {
    const user = userEvent.setup();
    renderAppRoutes(`/admin/users/${LEADER_ID}`, adminTestSession);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /thu hồi tất cả/i })).toBeInTheDocument(),
    );
    await user.click(screen.getByRole("button", { name: /thu hồi tất cả/i }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/thu hồi tất cả phiên/i)).toBeInTheDocument();
  });

  it("'Xóa tài khoản' triggers destructive confirm and succeeds", async () => {
    const user = userEvent.setup();
    renderAppRoutes(`/admin/users/${LEADER_ID}`, adminTestSession);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /xóa tài khoản/i })).toBeInTheDocument(),
    );
    await user.click(screen.getByRole("button", { name: /xóa tài khoản/i }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/xóa tài khoản/i)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: /^xóa$/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("403 from status change is handled without crash", async () => {
    const user = userEvent.setup();
    server.use(
      http.patch(/\/api\/auth\/admin\/users\/.*\/status/, () =>
        HttpResponse.json(
          {
            success: false,
            message: "Không có quyền.",
            data: null,
            meta: null,
            error: { code: "FORBIDDEN", details: [] },
          },
          { status: 403 },
        ),
      ),
    );
    renderAppRoutes(`/admin/users/${LEADER_ID}`, adminTestSession);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /tạm khóa/i })).toBeInTheDocument(),
    );
    await user.click(screen.getByRole("button", { name: /tạm khóa/i }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /tạm khóa/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});

// ─── C2.7: Audit logs ─────────────────────────────────────────────────────

describe("Admin /admin/audit-logs route", () => {
  it("shows audit log table to SYSTEM_ADMIN", async () => {
    renderAppRoutes("/admin/audit-logs", adminTestSession);
    await waitFor(() => expect(screen.getByRole("table")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByText(/user\.role\.add/)).toBeInTheDocument());
  });

  it("shows Forbidden to Teacher", async () => {
    renderAppRoutes("/admin/audit-logs", teacherTestSession);
    await waitFor(() =>
      expect(screen.getByText(/không đủ quyền truy cập/i)).toBeInTheDocument(),
    );
  });

  it("filters by action via URL param", async () => {
    // Navigate directly to the filtered URL to avoid per-keystroke intermediate query races
    renderAppRoutes("/admin/audit-logs?action=user.status", adminTestSession);
    await waitFor(() => {
      expect(screen.getByText(/user\.status\.suspend/)).toBeInTheDocument();
      expect(screen.queryByText(/user\.role\.add/)).toBeNull();
    });
  });

  it("filters by target_user_id: no match shows empty state", async () => {
    const user = userEvent.setup();
    renderAppRoutes("/admin/audit-logs", adminTestSession);
    await waitFor(() => expect(screen.getByRole("table")).toBeInTheDocument());
    const targetInput = screen.getByLabelText(/id người dùng bị ảnh hưởng/i);
    await user.type(targetInput, "00000000-0000-0000-0000-000000000000");
    await waitFor(() =>
      expect(screen.getByText(/không có nhật ký nào/i)).toBeInTheDocument(),
    );
  });

  it("'Xem nhật ký' link from user detail includes target_user_id", async () => {
    renderAppRoutes(`/admin/users/${ADMIN_ID}`, adminTestSession);
    await waitFor(() =>
      expect(screen.getByRole("link", { name: /xem nhật ký/i })).toBeInTheDocument(),
    );
    const link = screen.getByRole("link", { name: /xem nhật ký/i });
    expect(link.getAttribute("href")).toContain(`target_user_id=${ADMIN_ID}`);
  });
});

// ─── utils: defaultLandingPath ────────────────────────────────────────────

describe("defaultLandingPath with SYSTEM_ADMIN", () => {
  it("sends SYSTEM_ADMIN-only to /admin/users", () => {
    const admin = buildMockAuthUser({
      id: "x",
      email: "a@b.c",
      display_name: "A",
      roles: ["SYSTEM_ADMIN"],
    });
    expect(defaultLandingPath(admin)).toBe("/admin/users");
  });

  it("sends SYSTEM_ADMIN+TEACHER to /teacher", () => {
    const admin = buildMockAuthUser({
      id: "x",
      email: "a@b.c",
      display_name: "A",
      roles: ["SYSTEM_ADMIN", "TEACHER"],
    });
    expect(defaultLandingPath(admin)).toBe("/teacher");
  });

  it("sends SYSTEM_ADMIN+STUDENT to /my-work", () => {
    const admin = buildMockAuthUser({
      id: "x",
      email: "a@b.c",
      display_name: "A",
      roles: ["SYSTEM_ADMIN", "STUDENT"],
    });
    expect(defaultLandingPath(admin)).toBe("/my-work");
  });
});
