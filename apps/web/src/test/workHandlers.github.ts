import { http } from "msw";

import type { RepositoryDto } from "@/lib/api/work/dto";
import { envelope, envelopeError } from "@/test/classroomHandlers";
import { failure, record, type BaseWorkFixture, type WorkError } from "@/test/workHandlers.shared";

export interface GitHubFixture {
  repository?: RepositoryDto;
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
    http.get(path, () => {
      const current = fixture.repository ?? buildRepository();
      if (current.status === "PENDING" && pending > 0) {
        pending -= 1;
        if (pending === 0) fixture.repository = { ...current, status: "CONNECTED" };
      }
      return envelope(fixture.repository ?? current);
    }),
    http.post(path, async ({ request, params }) => {
      const body = await record(request, fixture, `/projects/${String(params.projectId)}/github/repository/`);
      if (fixture.repositoryWriteError) return failure(fixture.repositoryWriteError);
      const current = fixture.repository ?? buildRepository();
      if (body.expected_connection_generation !== (current.connection_generation ?? 0)) {
        return envelopeError(409, "CONNECTION_GENERATION_MISMATCH", "Generation đã đổi.");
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
        connection_generation: (current.connection_generation ?? 0) + 1,
      };
      return envelope(fixture.repository, { status: 202 });
    }),
    http.delete(path, async ({ request, params }) => {
      await record(request, fixture, `/projects/${String(params.projectId)}/github/repository/`);
      if (fixture.repositoryWriteError) return failure(fixture.repositoryWriteError);
      const current = fixture.repository ?? buildRepository();
      fixture.repository = { ...current, status: "DISCONNECTED", github_repo_owner: null, github_repo_name: null, github_default_branch: null };
      return envelope(fixture.repository, { status: 202 });
    }),
  ];
}
