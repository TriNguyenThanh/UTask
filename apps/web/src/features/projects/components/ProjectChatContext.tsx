import { useEffect, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { useAgentChatContext } from "@/features/agent-chat/AgentChatWorkspace";
import { useProjectWorkspaceContext } from "@/features/projects/routes/ProjectWorkspaceLayout";

/** Reuses already loaded workspace IDs; selecting context never issues an AI request. */
export function ProjectChatContext() {
  const chat = useAgentChatContext();
  const { workspace } = useProjectWorkspaceContext();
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
  const setTargets = chat?.setTargets;
  const setTarget = chat?.setTarget;
  useEffect(() => {
    setTargets?.(targets);
  }, [setTargets, targets]);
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
