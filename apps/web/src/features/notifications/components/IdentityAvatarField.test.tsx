import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse, type HttpHandler } from "msw";
import { describe, expect, it, vi } from "vitest";

import type { AuthUser } from "@/features/auth/types";
import { IdentityProfilePage } from "@/features/notifications/components/IdentityProfilePage";
import { createMemoryRepository } from "@/mocks/data/storage";
import { createAuthHandlers } from "@/mocks/handlers/auth";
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

const png = () => new File(["x"], "avatar.png", { type: "image/png" });

function failure(status: number, code: string) {
  return HttpResponse.json(
    { success: false, message: "x", data: null, meta: null, error: { code, details: [] } },
    { status },
  );
}

describe("IdentityAvatarField", () => {
  it("uploads through presign, storage and confirm, then shows the new picture", async () => {
    const user = userEvent.setup();
    setup();

    await user.upload(await screen.findByLabelText("Chọn ảnh đại diện"), png());

    const image = await screen.findByRole("img", { name: /Ảnh đại diện của/ });
    expect(image).toHaveAttribute("src", expect.stringContaining("/avatars/"));
    expect(screen.getByRole("button", { name: "Xóa ảnh" })).toBeInTheDocument();
  });

  it("sends the file's type and size when asking for the upload address", async () => {
    let body: unknown;
    const user = userEvent.setup();
    setup(
      {},
      http.post("/api/auth/users/me/avatar/presigned-url", async ({ request }) => {
        body = await request.json();
        return failure(400, "INVALID_IMAGE_TYPE");
      }),
    );

    await user.upload(await screen.findByLabelText("Chọn ảnh đại diện"), png());

    await waitFor(() => expect(body).toEqual({ file_name: "avatar.png", content_type: "image/png", file_size: 1 }));
  });

  it("rejects a non-image locally without calling the server", async () => {
    let called = false;
    const user = userEvent.setup({ applyAccept: false });
    setup(
      {},
      http.post("/api/auth/users/me/avatar/presigned-url", () => {
        called = true;
        return failure(500, "UNEXPECTED");
      }),
    );

    await user.upload(
      await screen.findByLabelText("Chọn ảnh đại diện"),
      new File(["x"], "notes.pdf", { type: "application/pdf" }),
    );

    expect(await screen.findByText("Chỉ hỗ trợ ảnh JPEG, PNG hoặc WebP.")).toBeInTheDocument();
    expect(called).toBe(false);
  });

  it("rejects an image over 5 MB locally", async () => {
    const user = userEvent.setup();
    setup();

    await user.upload(
      await screen.findByLabelText("Chọn ảnh đại diện"),
      new File([new ArrayBuffer(5 * 1024 * 1024 + 1)], "big.png", { type: "image/png" }),
    );

    expect(await screen.findByText("Ảnh không được vượt quá 5 MB.")).toBeInTheDocument();
  });

  it("says the feature is off when the server does not expose avatar routes", async () => {
    const user = userEvent.setup();
    setup({}, http.post("/api/auth/users/me/avatar/presigned-url", () => failure(404, "RESOURCE_NOT_FOUND")));

    await user.upload(await screen.findByLabelText("Chọn ảnh đại diện"), png());

    expect(await screen.findByText("Tính năng ảnh đại diện hiện chưa được bật.")).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /Ảnh đại diện của/ })).not.toBeInTheDocument();
  });

  it("reports a storage failure and keeps the previous picture", async () => {
    const user = userEvent.setup();
    setup(
      { avatar_url: "https://mock-storage.utask.test/avatars/old.png" },
      http.put("https://mock-storage.utask.test/avatars/*", () => new HttpResponse(null, { status: 403 })),
    );

    await user.upload(await screen.findByLabelText("Chọn ảnh đại diện"), png());

    expect(await screen.findByText("Không tải được ảnh lên. Hãy chọn lại ảnh và thử lại.")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Ảnh đại diện của/ })).toHaveAttribute(
      "src",
      "https://mock-storage.utask.test/avatars/old.png",
    );
  });

  it("removes the picture and falls back to initials", async () => {
    const user = userEvent.setup();
    setup({ avatar_url: "https://mock-storage.utask.test/avatars/old.png" });

    await user.click(await screen.findByRole("button", { name: "Xóa ảnh" }));

    await waitFor(() => expect(screen.queryByRole("img", { name: /Ảnh đại diện của/ })).not.toBeInTheDocument());
    expect(screen.queryByRole("button", { name: "Xóa ảnh" })).not.toBeInTheDocument();
  });
});
