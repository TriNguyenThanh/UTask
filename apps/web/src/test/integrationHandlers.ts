import { http, HttpResponse, type HttpHandler } from "msw";

import type { GitHubAccountDto, GitHubInstallationDto, GitHubRepositoryDto } from "@/lib/api/integration/dto";

export interface IntegrationCall {
  method: string;
  path: string;
  body: Record<string, unknown> | null;
}

export interface IntegrationFixture {
  account?: GitHubAccountDto;
  installations?: GitHubInstallationDto[];
  /** Repository theo `installation_id`. */
  repositories?: Record<string, GitHubRepositoryDto[]>;
  /** Cắt danh sách repository thành trang cỡ này để thử "Tải thêm". */
  repositoryPageSize?: number;
  /** Mọi lệnh trả lỗi này (envelope riêng của Integration: `{success:false, error:{code,message}}`). */
  error?: { status: number; code: string; message: string };
  /** Chỉ các lệnh ghi (thu hồi, bắt đầu liên kết/cài App) trả lỗi này; đọc vẫn thành công. */
  writeError?: { status: number; code: string; message: string };
  calls?: IntegrationCall[];
}

export function buildGitHubAccount(overrides: Partial<GitHubAccountDto> = {}): GitHubAccountDto {
  return {
    user_id: "11111111-1111-4111-8111-111111111111",
    status: "UNLINKED",
    github_user_id: null,
    github_username: null,
    verified_at: null,
    linked_at: null,
    revoked_at: null,
    source_version: 0,
    authorization_status: "NOT_AUTHORIZED",
    ...overrides,
  };
}

export function buildLinkedAccount(overrides: Partial<GitHubAccountDto> = {}): GitHubAccountDto {
  return buildGitHubAccount({
    status: "LINKED",
    github_user_id: "12345",
    github_username: "My-Login",
    verified_at: "2026-10-18T03:00:00Z",
    linked_at: "2026-10-18T03:00:00Z",
    source_version: 1,
    authorization_status: "ACTIVE",
    ...overrides,
  });
}

const ok = <T,>(data: T) => HttpResponse.json({ success: true, data });
const fail = (error: NonNullable<IntegrationFixture["error"]>) =>
  HttpResponse.json({ success: false, error: { code: error.code, message: error.message } }, { status: error.status });

/** Handler Integration theo hợp đồng `integration-service-v1.yaml`; lỗi dùng envelope riêng, không có `message` ngoài. */
export function integrationHandlers(fixture: IntegrationFixture): HttpHandler[] {
  const record = (method: string, path: string, body: Record<string, unknown> | null = null) =>
    fixture.calls?.push({ method, path, body });
  return [
    http.get("/api/integrations/api/v1/github/account", () => {
      record("GET", "/account");
      if (fixture.error) return fail(fixture.error);
      return ok(fixture.account ?? buildGitHubAccount());
    }),
    http.delete("/api/integrations/api/v1/github/account", () => {
      record("DELETE", "/account");
      if (fixture.error ?? fixture.writeError) return fail((fixture.error ?? fixture.writeError)!);
      fixture.account = buildGitHubAccount({ status: "REVOKED", revoked_at: "2026-10-19T00:00:00Z", source_version: 2, authorization_status: "REVOKED" });
      return ok(fixture.account);
    }),
    http.post("/api/integrations/api/v1/github/authorizations/start", () => {
      record("POST", "/authorizations/start");
      if (fixture.error ?? fixture.writeError) return fail((fixture.error ?? fixture.writeError)!);
      return ok({
        authorization_url: "https://github.com/login/oauth/authorize?client_id=app&state=abc",
        expires_at: "2026-10-19T00:10:00Z",
      });
    }),
    http.post("/api/integrations/api/v1/github/authorizations/complete", async ({ request }) => {
      record("POST", "/authorizations/complete", (await request.json()) as Record<string, unknown>);
      if (fixture.error) return fail(fixture.error);
      fixture.account = buildLinkedAccount();
      return ok(fixture.account);
    }),
    http.get("/api/integrations/api/v1/github/installations", () => {
      record("GET", "/installations");
      if (fixture.error) return fail(fixture.error);
      return ok({ items: fixture.installations ?? [], next_page: null });
    }),
    http.get("/api/integrations/api/v1/github/installations/:installationId/repositories", ({ request, params }) => {
      const page = Number(new URL(request.url).searchParams.get("page") ?? 1);
      record("GET", `/installations/${String(params.installationId)}/repositories?page=${page}`);
      if (fixture.error) return fail(fixture.error);
      const all = fixture.repositories?.[String(params.installationId)] ?? [];
      const size = fixture.repositoryPageSize ?? 100;
      const items = all.slice((page - 1) * size, page * size);
      return ok({ items, next_page: page * size < all.length ? page + 1 : null });
    }),
    http.post("/api/integrations/api/v1/github/installations/start", () => {
      record("POST", "/installations/start");
      if (fixture.error ?? fixture.writeError) return fail((fixture.error ?? fixture.writeError)!);
      return ok({ installation_url: "https://github.com/apps/utask/installations/new?state=abc", expires_at: "2026-10-19T00:10:00Z" });
    }),
    http.post("/api/integrations/api/v1/github/installations/complete", async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      record("POST", "/installations/complete", body);
      if (fixture.error) return fail(fixture.error);
      if (body.setup_action === "request") return ok({ status: "PENDING_APPROVAL", installation_id: String(body.installation_id) });
      return ok({ status: "ACTIVE", ...buildInstallation({ installation_id: String(body.installation_id) }) });
    }),
  ];
}

export function buildInstallation(overrides: Partial<GitHubInstallationDto> = {}): GitHubInstallationDto {
  return {
    installation_id: "900",
    app_id: "1",
    account: { id: "7", login: "nhom-nexus", type: "Organization" },
    repository_selection: "selected",
    suspended_at: null,
    ...overrides,
  };
}

export function buildGitHubRepository(overrides: Partial<GitHubRepositoryDto> = {}): GitHubRepositoryDto {
  return { repository_id: "5001", name: "nexus", full_name: "nhom-nexus/nexus", private: false, ...overrides };
}
