import { useSearchParams } from "react-router-dom";

import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageSkeleton } from "@/components/feedback/PageSkeleton";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAdminAuditLogs } from "@/features/admin/hooks";
import type { AdminAuditLogsParams } from "@/lib/api/identity/admin";

export function Component() {
  const [searchParams, setSearchParams] = useSearchParams();

  const page = Number(searchParams.get("page") ?? "1");
  const params: AdminAuditLogsParams = {
    action: searchParams.get("action") || undefined,
    actor_id: searchParams.get("actor_id") || undefined,
    target_user_id: searchParams.get("target_user_id") || undefined,
    created_from: searchParams.get("created_from") || undefined,
    created_to: searchParams.get("created_to") || undefined,
    page,
    limit: 20,
  };

  const { data, isLoading, isError, error, refetch } = useAdminAuditLogs(params);

  function setParam(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (!value) next.delete(key);
    else next.set(key, value);
    next.delete("page");
    setSearchParams(next);
  }

  function goPage(p: number) {
    const next = new URLSearchParams(searchParams);
    next.set("page", String(p));
    setSearchParams(next);
  }

  if (isLoading) return <PageSkeleton label="Đang tải nhật ký kiểm toán" />;
  if (isError) {
    return (
      <div className="p-6">
        <ErrorState error={error} onRetry={() => void refetch()} />
      </div>
    );
  }

  const logs = data?.logs ?? [];
  const meta = data?.meta;

  return (
    <div className="space-y-6 p-4 md:p-6">
      <PageHeader title="Nhật ký kiểm toán" description="Theo dõi các thao tác quản trị viên trên hệ thống." />

      {/* Filters */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div className="space-y-1">
          <Label htmlFor="al-action" className="text-xs text-muted-foreground">
            Hành động
          </Label>
          <Input
            id="al-action"
            className="h-8"
            placeholder="Ví dụ: user.role.add"
            value={searchParams.get("action") ?? ""}
            onChange={(e) => setParam("action", e.target.value)}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="al-actor" className="text-xs text-muted-foreground">
            ID người thực hiện
          </Label>
          <Input
            id="al-actor"
            className="h-8"
            placeholder="UUID"
            value={searchParams.get("actor_id") ?? ""}
            onChange={(e) => setParam("actor_id", e.target.value)}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="al-target" className="text-xs text-muted-foreground">
            ID người dùng bị ảnh hưởng
          </Label>
          <Input
            id="al-target"
            className="h-8"
            placeholder="UUID"
            value={searchParams.get("target_user_id") ?? ""}
            onChange={(e) => setParam("target_user_id", e.target.value)}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="al-from" className="text-xs text-muted-foreground">
            Từ ngày
          </Label>
          <Input
            id="al-from"
            type="datetime-local"
            className="h-8"
            value={searchParams.get("created_from") ?? ""}
            onChange={(e) => setParam("created_from", e.target.value ? new Date(e.target.value).toISOString() : "")}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="al-to" className="text-xs text-muted-foreground">
            Đến ngày
          </Label>
          <Input
            id="al-to"
            type="datetime-local"
            className="h-8"
            value={searchParams.get("created_to") ?? ""}
            onChange={(e) => setParam("created_to", e.target.value ? new Date(e.target.value).toISOString() : "")}
          />
        </div>
      </div>

      {/* Table */}
      {logs.length === 0 ? (
        <EmptyState title="Không có nhật ký nào" description="Thử thay đổi bộ lọc." />
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <table className="w-full text-sm">
            <thead className="border-b bg-muted/50">
              <tr>
                <th className="px-4 py-2 text-left font-medium">Thời gian</th>
                <th className="px-4 py-2 text-left font-medium">Hành động</th>
                <th className="px-4 py-2 text-left font-medium">Người thực hiện</th>
                <th className="px-4 py-2 text-left font-medium">Đối tượng</th>
                <th className="px-4 py-2 text-left font-medium">IP</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {logs.map((log) => (
                <tr key={log.id} className="hover:bg-muted/30">
                  <td className="px-4 py-3 whitespace-nowrap text-xs text-muted-foreground">
                    {new Date(log.created_at).toLocaleString("vi-VN")}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">{log.action}</td>
                  <td className="px-4 py-3 text-xs font-mono text-muted-foreground">
                    {log.actor_id ? (
                      <a
                        href={`/admin/users/${log.actor_id}`}
                        className="hover:underline"
                      >
                        {log.actor_id.slice(0, 8)}…
                      </a>
                    ) : (
                      "Hệ thống"
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs font-mono text-muted-foreground">
                    {log.target_user_id ? (
                      <a
                        href={`/admin/users/${log.target_user_id}`}
                        className="hover:underline"
                      >
                        {log.target_user_id.slice(0, 8)}…
                      </a>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">{log.ip_address}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {meta && meta.total_pages > 1 ? (
        <div className="flex items-center justify-between text-sm text-muted-foreground">
          <span>
            Trang {meta.page}/{meta.total_pages} · {meta.total} bản ghi
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={meta.page <= 1}
              onClick={() => goPage(meta.page - 1)}
            >
              Trước
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={meta.page >= meta.total_pages}
              onClick={() => goPage(meta.page + 1)}
            >
              Tiếp
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
