import {
  AgentChatWorkspace,
  useAgentChatContext,
} from "@/features/agent-chat/AgentChatWorkspace";
import type { ChatEntityLabels } from "@/features/agent-chat/types";

import { createContext, useContext, useEffect, useMemo } from "react";
import { Link, Outlet, useLocation, useParams } from "react-router-dom";

import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { ForbiddenPage } from "@/components/feedback/ForbiddenPage";
import { PageSkeleton } from "@/components/feedback/PageSkeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Breadcrumbs } from "@/components/navigation/Breadcrumbs";
import { segmentedTabClass, segmentedTabsListClass } from "@/components/navigation/segmentedTabs";
import { ApiError } from "@/lib/api/errors";
import { isRealService } from "@/lib/config/services";
import type { WorkProjectShell } from "@/lib/api/work/adapters";
import { useWorkProject, useWorkspaceReal } from "@/lib/query/workHooks";
import { useUserNames } from "@/lib/query/teacherClassHooks";

export interface RealProjectContextValue {
  projectId: string;
  shell: WorkProjectShell;
}

const RealProjectContext = createContext<RealProjectContextValue | null>(null);

export function useRealProjectContext(): RealProjectContextValue {
  const ctx = useContext(RealProjectContext);
  if (!ctx) throw new Error("useRealProjectContext must be used inside RealProjectLayout");
  return ctx;
}

export function RealProjectLayout() {
  const { projectId = "" } = useParams();
  const query = useWorkProject(projectId);

  if (query.isPending) {
    return <PageSkeleton label="Đang tải dự án" />;
  }

  const error = query.error;
  if (error instanceof ApiError && error.status === 404) {
    return (
      <div className="p-6">
        <EmptyState
          title="Không tìm thấy dự án"
          description="Dự án không tồn tại hoặc bạn không có quyền truy cập."
          action={
            <Button asChild size="sm" variant="outline">
              <Link to="/projects">Về danh sách dự án</Link>
            </Button>
          }
        />
      </div>
    );
  }
  if (error instanceof ApiError && error.status === 403) {
    return <ForbiddenPage />;
  }
  if (error !== null) {
    return (
      <div className="p-6">
        <ErrorState error={error} onRetry={() => void query.refetch()} />
      </div>
    );
  }

  if (!query.data) {
    return <PageSkeleton label="Đang tải dự án" />;
  }

  return <RealProjectLayoutInner projectId={projectId} shell={query.data} />;
}

/**
 * Các tab đã nối API Work. Mã nguồn cần Integration thật; Cài đặt chỉ dành cho Trưởng nhóm
 * (khớp với `RequireProjectManagePermission`).
 */
function realTabs(canManage: boolean) {
  return [
    { id: "backlog", label: "Backlog" },
    { id: "board", label: "Bảng công việc" },
    { id: "info", label: "Thông tin" },
    ...(isRealService("integrations") ? [{ id: "code", label: "Mã nguồn" }] : []),
    ...(canManage ? [{ id: "settings", label: "Cài đặt" }] : []),
  ];
}

function RealProjectChatLabels({ shell }: Readonly<{ shell: WorkProjectShell }>) {
  const chat = useAgentChatContext();
  const open = chat?.open ?? false;
  const setEntityLabels = chat?.setEntityLabels;
  const workspaceQuery = useWorkspaceReal(shell, "backlog", open);
  const missingMemberIds = useMemo(
    () =>
      open
        ? shell.members
            .filter((member) => member.display_name.trim() === "")
            .map((member) => member.user_id)
        : [],
    [open, shell.members],
  );
  const namesQuery = useUserNames(missingMemberIds);

  useEffect(() => {
    if (!open || !setEntityLabels) return;
    const members: Record<string, string> = {};
    for (const member of shell.members) {
      if (member.display_name.trim()) {
        members[member.user_id] = member.display_name.trim();
      }
    }
    if (namesQuery.data) {
      for (const [id, name] of namesQuery.data) {
        if (name.trim()) members[id] = name.trim();
      }
    }
    const workspace = workspaceQuery.data;
    if (!workspace) {
      setEntityLabels({ members });
      return;
    }
    for (const issue of workspace.issues) {
      if (issue.assignee?.userId && issue.assignee.displayName.trim()) {
        members[issue.assignee.userId] = issue.assignee.displayName.trim();
      }
    }
    setEntityLabels({
      states: Object.fromEntries(workspace.states.map((state) => [state.id, state.name])),
      sprints: Object.fromEntries(workspace.sprints.map((sprint) => [sprint.id, sprint.name])),
      tasks: Object.fromEntries(
        workspace.issues.map((issue) => [issue.id, `${issue.key} — ${issue.title}`]),
      ),
      members,
    });
  }, [open, setEntityLabels, namesQuery.data, shell.members, workspaceQuery.data]);

  return null;
}

function RealProjectLayoutInner({
  projectId,
  shell,
}: Readonly<{
  projectId: string;
  shell: WorkProjectShell;
}>) {
  const contextValue = useMemo<RealProjectContextValue>(
    () => ({ projectId, shell }),
    [projectId, shell],
  );
  const initialEntityLabels = useMemo<Partial<ChatEntityLabels>>(
    () => ({
      members: Object.fromEntries(
        shell.members
          .filter((member) => member.display_name.trim() !== "")
          .map((member) => [member.user_id, member.display_name]),
      ),
    }),
    [shell.members],
  );

  const { project } = shell;
  const isArchived = project.archived_at !== null;
  const isReadOnly = shell.myRole === null;

  const { pathname } = useLocation();
  // Board chiếm trọn chiều cao viewport trên desktop để từng cột tự cuộn.
  const onBoard = pathname === `/projects/${projectId}/board`;
  // Build subtitle line (drop empty parts)
  const parts = [shell.classCode, shell.className, shell.groupName].filter(Boolean);
  const subtitle = parts.join(" • ");

  return (
    <RealProjectContext.Provider value={contextValue}>
      <AgentChatWorkspace
        projectId={projectId}
        projectName={project.name}
        initialEntityLabels={initialEntityLabels}
        canApplyPlans={!isArchived && !isReadOnly}
        canApplyLeaderActions={!isArchived && shell.myRole === "LEADER"}
      >
      <RealProjectChatLabels shell={shell} />
      <div className={onBoard ? "flex min-h-full flex-col lg:h-full" : "flex min-h-full flex-col"}>
        <header className="shrink-0 border-b px-4 pt-4 md:px-6">
          <Breadcrumbs
            items={[
              { label: "Dự án", to: "/projects" },
              { label: project.name },
            ]}
          />
          <div className="flex flex-wrap items-start justify-between gap-3 pt-2">
            <div>
              <h1 className="text-xl font-bold tracking-tight">{project.name}</h1>
              {subtitle ? (
                <p className="mt-0.5 text-xs text-muted-foreground">{subtitle}</p>
              ) : null}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline" className="font-mono text-xs font-bold tracking-wider">
                {project.identifier}
              </Badge>
              {isArchived ? (
                <Badge variant="secondary">Đã lưu trữ</Badge>
              ) : null}
              {isReadOnly ? (
                <Badge variant="secondary">Chế độ chỉ xem</Badge>
              ) : null}
            </div>
          </div>
          <nav
            aria-label="Project navigation"
            className={`${segmentedTabsListClass} my-3`}
          >
            {realTabs(shell.myRole === "LEADER").map((tab) => {
              const to = `/projects/${projectId}/${tab.id}`;
              const isActive = pathname === to;
              return (
                <Link
                  key={tab.id}
                  to={to}
                  aria-current={isActive ? "page" : undefined}
                  className={segmentedTabClass(isActive)}
                >
                  {tab.label}
                </Link>
              );
            })}
          </nav>
        </header>
        <Outlet />
      </div>
      </AgentChatWorkspace>
    </RealProjectContext.Provider>
  );
}

export function Component() {
  return <RealProjectLayout />;
}
