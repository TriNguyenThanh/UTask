import { http } from "msw";

import type { GitHubLinkDto, ProjectGitHubActivityDto, RepositoryDto } from "@/lib/api/work/dto";
import { envelope, envelopeError } from "@/test/classroomHandlers";
import { failure, record, type BaseWorkFixture, type WorkError } from "@/test/workHandlers.shared";

export interface GitHubFixture {
  repository?: RepositoryDto;
  activity?: ProjectGitHubActivityDto;
  /** Liên kết GitHub theo `task_id`. */
  githubLinks?: Record<string, GitHubLinkDto[]>;
  /** Lệnh xác nhận/gỡ liên kết trả lỗi này. */
  linkWriteError?: WorkError;
  /** Danh sách liên kết của task trả lỗi này. */
  linksReadError?: WorkError;
  activityError?: WorkError;
  /** Lệnh ghi repository trả lỗi này. */
  repositoryWriteError?: WorkError;
  /** Số lần `GET repository` còn trả `PENDING` sau khi chọn repo, rồi mới `CONNECTED`. */
  repositoryPendingPolls?: number;
}

export function buildRepository(overrides: Partial<RepositoryDto> = {}): RepositoryDto {
  return {
    project_id: "project-1",
    github_repo_id: null,
    github_repo_owner: null,
    github_repo_name: null,
    github_default_branch: null,
    operation_id: null,
    status: null,
    connection_generation: null,
    source_version: null,
    synced_at: null,
    command_generation: 0,
    ...overrides,
  };
}

export function githubHandlers(fixture: GitHubFixture & BaseWorkFixture) {
  const path = "/api/work/projects/:projectId/github/repository/";
  let pending = 0;
  return [
    http.get("/api/work/tasks/:taskId/github-links/", ({ params }) => {
      if (fixture.linksReadError) return failure(fixture.linksReadError);
      return envelope(fixture.githubLinks?.[String(params.taskId)] ?? []);
    }),
    http.post("/api/work/tasks/:taskId/github-links/:linkId/confirm/", async ({ request, params }) => {
      await record(request, fixture, `/tasks/${String(params.taskId)}/github-links/${String(params.linkId)}/confirm/`);
      if (fixture.linkWriteError) return failure(fixture.linkWriteError);
      const link = fixture.githubLinks?.[String(params.taskId)]?.find((row) => row.id === params.linkId);
      if (!link) return envelopeError(404, "RESOURCE_NOT_FOUND", "Không tìm thấy liên kết.");
      link.confirmation_status = "CONFIRMED";
      return envelope(link);
    }),
    http.delete("/api/work/tasks/:taskId/github-links/:linkId/", async ({ request, params }) => {
      await record(request, fixture, `/tasks/${String(params.taskId)}/github-links/${String(params.linkId)}/`);
      if (fixture.linkWriteError) return failure(fixture.linkWriteError);
      const key = String(params.taskId);
      if (fixture.githubLinks?.[key]) fixture.githubLinks[key] = fixture.githubLinks[key].filter((row) => row.id !== params.linkId);
      return envelope({ unlinked_id: String(params.linkId) });
    }),
    http.get("/api/work/projects/:projectId/github/activity/", () => {
      if (fixture.activityError) return failure(fixture.activityError);
      return envelope(fixture.activity ?? buildGitHubActivity({ status: "DISCONNECTED", repo_id: null, repo_owner: null, repo_name: null, default_branch: null, connection_generation: 0, open_pull_requests_count: 0, branches: [], commits: [], pull_requests: [], issues: [], synced_at: null }));
    }),
    http.get(path, () => {
      const current = fixture.repository ?? buildRepository();
      if (current.status === "PENDING" && pending > 0) {
        pending -= 1;
        if (pending === 0) fixture.repository = { ...current, status: "CONNECTED", connection_generation: current.command_generation };
      }
      return envelope(fixture.repository ?? current);
    }),
    http.post(path, async ({ request, params }) => {
      const body = await record(request, fixture, `/projects/${String(params.projectId)}/github/repository/`);
      if (fixture.repositoryWriteError) return failure(fixture.repositoryWriteError);
      const current = fixture.repository ?? buildRepository();
      // Backend so `expected_connection_generation` với `command_generation` (thế hệ lệnh lớn nhất), không phải
      // `connection_generation` (`services/operations.py: command_generation`).
      if (body.expected_connection_generation !== current.command_generation) {
        return envelopeError(409, "VERSION_CONFLICT", "Kết nối đã được cập nhật. Vui lòng tải lại dữ liệu.");
      }
      pending = fixture.repositoryPendingPolls ?? 1;
      fixture.repository = {
        ...current,
        github_repo_id: String(body.github_repo_id),
        github_repo_owner: "nhom-nexus",
        github_repo_name: "nexus",
        github_default_branch: "main",
        operation_id: String(body.operation_id),
        status: "PENDING",
        // Lệnh được nhận thì thế hệ lệnh tăng ngay; `connection_generation` chỉ đổi khi kết nối hoàn tất.
        command_generation: current.command_generation + 1,
      };
      return envelope(fixture.repository, { status: 202 });
    }),
    http.delete(path, async ({ request, params }) => {
      const body = await record(request, fixture, `/projects/${String(params.projectId)}/github/repository/`);
      if (fixture.repositoryWriteError) return failure(fixture.repositoryWriteError);
      // Backend (`DisconnectRepositorySerializer`) bắt buộc cả hai trường trong body.
      if (typeof body.operation_id !== "string" || typeof body.expected_connection_generation !== "number") {
        return envelopeError(400, "VALIDATION_ERROR", "Dữ liệu không hợp lệ.");
      }
      const current = fixture.repository ?? buildRepository();
      if (body.expected_connection_generation !== current.command_generation) {
        return envelopeError(409, "VERSION_CONFLICT", "Kết nối đã được cập nhật. Vui lòng tải lại dữ liệu.");
      }
      fixture.repository = {
        ...current,
        status: "DISCONNECTED",
        github_repo_owner: null,
        github_repo_name: null,
        github_default_branch: null,
        command_generation: current.command_generation + 1,
        connection_generation: current.command_generation + 1,
      };
      return envelope(fixture.repository, { status: 202 });
    }),
  ];
}

export function buildGitHubActivity(overrides: Partial<ProjectGitHubActivityDto> = {}): ProjectGitHubActivityDto {
  return {
    project_id: "project-1",
    status: "CONNECTED",
    repo_id: "5001",
    repo_owner: "nhom-nexus",
    repo_name: "nexus",
    default_branch: "main",
    connection_generation: 1,
    open_pull_requests_count: 1,
    branches: [{ name: "feature/login", sha: "abc", url: "https://github.com/nhom-nexus/nexus/tree/feature/login", linked_task_ids: ["t1"] }],
    commits: [{ id: "c1", title: "NEXUS-1 thêm form đăng nhập", url: "https://github.com/nhom-nexus/nexus/commit/c1", occurred_at: "2026-10-18T03:00:00Z", linked_task_ids: [] }],
    pull_requests: [{ id: "42", title: "Đăng nhập", status: "OPEN", url: "https://github.com/nhom-nexus/nexus/pull/42", occurred_at: "2026-10-18T04:00:00Z", linked_task_ids: ["t1", "t2"] }],
    issues: [{ id: "7", title: "Lỗi nút gửi", status: "CLOSED", url: "javascript:alert(1)", occurred_at: "2026-10-17T04:00:00Z" }],
    synced_at: "2026-10-18T04:05:00Z",
    cached: false,
    ...overrides,
  };
}

export function buildGitHubLink(overrides: Partial<GitHubLinkDto> = {}): GitHubLinkDto {
  return {
    id: "link-1",
    task_id: "t1",
    link_type: "PULL_REQUEST",
    github_ref_id: "42",
    github_title: "Đăng nhập",
    github_status: "OPEN",
    github_url: "https://github.com/nhom-nexus/nexus/pull/42",
    confirmation_status: "CONFIRMED",
    confirmed_at: "2026-10-18T05:00:00Z",
    is_verified: true,
    ...overrides,
  };
}
