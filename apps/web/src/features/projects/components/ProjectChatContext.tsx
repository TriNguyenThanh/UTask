import { useEffect, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { useAgentChatContext } from "@/features/agent-chat/AgentChatWorkspace";
import type { ChatEntityLabels } from "@/features/agent-chat/types";
import { useProjectWorkspaceContext } from "@/features/projects/routes/ProjectWorkspaceLayout";

/** Reuses already loaded workspace IDs; selecting context never issues an AI request. */
export function ProjectChatContext() {
  const chat = useAgentChatContext();
  const { workspace, assignees } = useProjectWorkspaceContext();
  const [params] = useSearchParams();
  const key = params.get("issue");
  const targets = useMemo(
    () => [
      ...workspace.issues.map((issue) => ({
        type: "task" as const,
        id: issue.id,
        label: issue.key + " — " + issue.title,
      })),
      ...workspace.sprints.map((sprint) => ({
        type: "sprint" as const,
        id: sprint.id,
        label: sprint.name,
      })),
    ],
    [workspace.issues, workspace.sprints],
  );
  const entityLabels = useMemo<ChatEntityLabels>(() => {
    const members: Record<string, string> = {};
    for (const issue of workspace.issues) {
      if (issue.assignee?.userId && issue.assignee.displayName) {
        members[issue.assignee.userId] = issue.assignee.displayName;
      }
    }
    for (const assignee of assignees) {
      if (assignee.userId && assignee.name) {
        members[assignee.userId] = assignee.name;
      }
    }
    return {
      states: Object.fromEntries(
        workspace.states.map((state) => [state.id, state.name]),
      ),
      sprints: Object.fromEntries(
        workspace.sprints.map((sprint) => [sprint.id, sprint.name]),
      ),
      tasks: Object.fromEntries(
        workspace.issues.map((issue) => [
          issue.id,
          `${issue.key} — ${issue.title}`,
        ]),
      ),
      members,
    };
  }, [workspace.states, workspace.sprints, workspace.issues, assignees]);
  const setTargets = chat?.setTargets;
  const setTarget = chat?.setTarget;
  const setEntityLabels = chat?.setEntityLabels;
  useEffect(() => {
    setTargets?.(targets);
  }, [setTargets, targets]);
  useEffect(() => {
    setEntityLabels?.(entityLabels);
  }, [setEntityLabels, entityLabels]);
  const issue = workspace.issues.find((item) => item.key === key);
  useEffect(() => {
    if (issue)
      setTarget?.({
        type: "task",
        id: issue.id,
        label: issue.key + " — " + issue.title,
      });
    else setTarget?.(null);
  }, [key, setTarget, issue?.id, issue?.key, issue?.title]);
  return null;
}
