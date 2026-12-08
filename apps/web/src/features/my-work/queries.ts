import { useQuery } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { myWorkOverviewRequest } from "@/features/my-work/api/myWork";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import { loadCourseEnrollments } from "@/lib/api/classroom/loaders";
import { loadMyWorkOverview } from "@/lib/api/work/myWork";
import { isRealService } from "@/lib/config/services";

export const myWorkKeys = {
  all: ["my-work"] as const,
  overview: ["my-work", "overview"] as const,
};

/**
 * Tổng quan dựng từ `/me/overview/` và `/me/tasks/` của Work, ghép với danh sách lớp của Classroom
 * (để có học kỳ và tên môn). Cần cả hai service thật; thiếu một thì giữ tổng quan demo,
 * khớp với bộ lọc handler trong `mocks/handlers.ts`.
 */
const useRealOverview = () => isRealService("work") && isRealService("classroom");

export function useMyWorkOverview() {
  const client = useApiClient();
  const { user } = useAuth();
  const real = useRealOverview();
  return useQuery({
    queryKey: real ? [...myWorkKeys.overview, user?.id ?? ""] : myWorkKeys.overview,
    queryFn: async () => {
      if (!real) return myWorkOverviewRequest(client);
      const userId = user?.id ?? "";
      const enrollments = await loadCourseEnrollments(client, userId);
      return loadMyWorkOverview(client, userId, enrollments);
    },
  });
}
