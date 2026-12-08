import type { HttpHandler } from "msw";

import { collabHandlers, type CollabFixture } from "@/test/workHandlers.collab";
import { projectHandlers, type ProjectFixture } from "@/test/workHandlers.projects";
import { metaHandlers } from "@/test/workHandlers.meta";
import { sprintHandlers, type SprintFixtureExtras } from "@/test/workHandlers.sprints";
import { taskHandlers, type TaskFixture } from "@/test/workHandlers.tasks";
import { githubHandlers, type GitHubFixture } from "@/test/workHandlers.github";
import { meHandlers, type MeFixture } from "@/test/workHandlers.me";

export { buildProject, buildProjectMember } from "@/test/workHandlers.projects";
export {
  buildDefaultStates,
  buildEpic,
  buildLabel,
  buildSprint,
  buildState,
  buildTask,
} from "@/test/workHandlers.tasks";
export type { WorkCall, WorkError } from "@/test/workHandlers.shared";

export { buildDashboard, buildProgress } from "@/test/workHandlers.sprints";
export { buildActivity, buildAttachment, buildComment, STORAGE_ORIGIN } from "@/test/workHandlers.collab";
export { buildGitHubActivity, buildGitHubLink, buildRepository } from "@/test/workHandlers.github";
export { buildMyTaskDto, buildMeTaskProject } from "@/test/workHandlers.me";

export type WorkFixture = ProjectFixture & TaskFixture & SprintFixtureExtras & CollabFixture & MeFixture & GitHubFixture;

/** `projects` là bắt buộc (nhóm Project); các nhóm khác bỏ trống thì trả danh sách rỗng. */
export function workHandlers(fixture: WorkFixture): HttpHandler[] {
  return [
    ...meHandlers(fixture),
    ...projectHandlers(fixture),
    ...taskHandlers(fixture),
    ...metaHandlers(fixture),
    ...sprintHandlers(fixture),
    ...collabHandlers(fixture),
    ...githubHandlers(fixture),
  ];
}
