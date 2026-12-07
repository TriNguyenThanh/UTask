import type { ApiClient } from "@/lib/api/client";
import { collectAllPages } from "@/lib/api/pagination";
import type { MyOverviewDto, MyTaskDto } from "@/lib/api/work/dto";
import { fetchPage, ROOT } from "@/lib/api/work/endpoints.shared";

/** Tổng quan cá nhân: bộ đếm task, dự án đang tham gia, task sắp tới. */
export async function getMyOverview(client: ApiClient): Promise<MyOverviewDto> {
  const { data } = await client.requestEnvelope<MyOverviewDto>(`${ROOT}/me/overview/`);
  return data;
}

/**
 * Tất cả task được giao cho người dùng hiện tại xuyên dự án (không bao gồm task đã xong).
 * Tải hết trang với `page_size=100`; bộ lọc subtask (`parent_id !== null`) thực hiện phía client.
 */
export function listMyTasks(client: ApiClient): Promise<MyTaskDto[]> {
  return collectAllPages((cursor) =>
    fetchPage<MyTaskDto>(client, "/me/tasks/", {
      cursor,
      pageSize: 100,
      params: { include_completed: "false" },
    }),
  );
}
