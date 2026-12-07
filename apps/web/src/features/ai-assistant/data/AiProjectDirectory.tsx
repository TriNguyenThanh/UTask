import { useEffect, useMemo } from "react";

import {
  publishProjectDirectory,
  type ProjectDirectoryEntry,
} from "@/features/ai-assistant/data/projectDirectory";
import { isRealService } from "@/lib/config/services";
import { useProjects } from "@/lib/query/studentFlowHooks";
import { useWorkProjects } from "@/lib/query/workHooks";

function usePublishProjectDirectory(entries: ProjectDirectoryEntry[] | undefined, isError: boolean) {
  useEffect(() => {
    if (entries) publishProjectDirectory({ status: "ready", entries });
    else publishProjectDirectory({ status: isError ? "error" : "loading", entries: [] });
  }, [entries, isError]);
}

function WorkProjectsSource() {
  const { data, isError } = useWorkProjects();
  const entries = useMemo(
    () => data?.cards.map((project) => ({ projectId: project.projectId, name: project.name, projectKey: project.identifier, myRole: project.myRole })),
    [data],
  );
  usePublishProjectDirectory(entries, isError);
  return null;
}

function DemoProjectsSource() {
  const { data, isError } = useProjects();
  const entries = useMemo(
    () =>
      data?.map((project) => ({
        projectId: project.projectId,
        name: project.name,
        projectKey: project.projectKey,
        myRole: project.role === "leader" ? ("LEADER" as const) : ("MEMBER" as const),
      })),
    [data],
  );
  usePublishProjectDirectory(entries, isError);
  return null;
}

/**
 * Đẩy danh sách dự án của người dùng vào kho cho resolver. Hai nguồn khác nhau theo cờ dịch vụ và hook không được gọi có
 * điều kiện, nên mỗi nguồn là một component riêng. Chỉ dựng khi khung chat đang mở và đã đăng nhập.
 */
export function AiProjectDirectory() {
  return isRealService("work") ? <WorkProjectsSource /> : <DemoProjectsSource />;
}
