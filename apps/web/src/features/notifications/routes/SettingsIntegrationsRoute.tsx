import { EmptyState } from "@/components/feedback/EmptyState";
import { SettingsHeader } from "@/features/notifications/components/SettingsHeader";
import { SettingsIntegrationsPage } from "@/features/notifications/components/SettingsIntegrationsPage";
import { isRealService } from "@/lib/config/services";

export function Component() {
  // Trang này đọc dữ liệu demo; khi Work đã thật mà tích hợp GitHub chưa thật thì không có nguồn dữ liệu đúng.
  if (isRealService("work") && !isRealService("integrations")) {
    return (
      <div className="page-container space-y-6 px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
        <SettingsHeader />
        <EmptyState
          title="Tích hợp GitHub chưa khả dụng"
          description="Tính năng kết nối GitHub chưa được bật nên bạn chưa thể kết nối hoặc ngắt kết nối tài khoản."
        />
      </div>
    );
  }
  return <SettingsIntegrationsPage />;
}

export default Component;
