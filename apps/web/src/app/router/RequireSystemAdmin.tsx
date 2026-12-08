import { Outlet } from "react-router-dom";

import { ForbiddenPage } from "@/components/feedback/ForbiddenPage";
import { useAuth } from "@/features/auth/AuthProvider";
import { defaultLandingPath } from "@/features/auth/utils";

/** Route guard for `/admin/*`. Blocks accounts without the SYSTEM_ADMIN role. */
export function RequireSystemAdmin() {
  const { user } = useAuth();
  if (!user?.roles.includes("SYSTEM_ADMIN")) {
    return (
      <ForbiddenPage
        title="Không đủ quyền truy cập"
        description="Khu vực này chỉ dành cho quản trị viên hệ thống."
        backTo={defaultLandingPath(user)}
        backLabel="Quay lại trang chủ"
      />
    );
  }
  return <Outlet />;
}
