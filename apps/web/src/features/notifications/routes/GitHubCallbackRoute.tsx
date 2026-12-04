import { LoaderCircle } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";

import { EmptyState } from "@/components/feedback/EmptyState";
import { Button } from "@/components/ui/button";
import { SettingsHeader } from "@/features/notifications/components/SettingsHeader";
import { githubErrorMessage } from "@/features/notifications/lib/githubAccount";
import { takeGitHubReturnPath } from "@/features/notifications/lib/githubReturn";
import { isRealService } from "@/lib/config/services";
import { useCompleteGitHubConsent, useCompleteGitHubInstallation } from "@/lib/query/integrationHooks";

const SETTINGS_PATH = "/settings/integrations";

function BackToSettings() {
  return (
    <Button asChild size="sm" variant="outline">
      <Link to={SETTINGS_PATH}>Về trang tích hợp</Link>
    </Button>
  );
}

const SETUP_ACTIONS = ["install", "update", "request"] as const;
type SetupAction = (typeof SETUP_ACTIONS)[number];

/**
 * GitHub gọi lại đây hai kiểu: cấp quyền tài khoản (`code` + `state`) hoặc cài App (`installation_id` +
 * `setup_action` + `state`). Mỗi kiểu gửi đúng một lần cho Integration rồi đưa người dùng về trang trước đó.
 */
function GitHubCallback() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const consent = useCompleteGitHubConsent();
  const installation = useCompleteGitHubInstallation();
  const started = useRef(false);
  const code = params.get("code");
  const state = params.get("state");
  const installationId = params.get("installation_id");
  const setupAction = params.get("setup_action");
  const denied = params.get("error");
  const action = SETUP_ACTIONS.find((value) => value === setupAction) as SetupAction | undefined;
  const isInstallation = installationId !== null;
  const ready = !denied && state !== null && (isInstallation ? action !== undefined : code !== null);

  useEffect(() => {
    // `state` dùng được một lần: StrictMode chạy effect hai lần nên phải chặn gửi lần hai.
    if (!ready || started.current) return;
    started.current = true;
    if (isInstallation) {
      installation.mutate(
        { state: state as string, installationId, setupAction: action as SetupAction },
        {
          onSuccess: (result) => {
            if (result.status === "PENDING_APPROVAL") {
              toast.info("Yêu cầu cài ứng dụng đã gửi. Chủ tổ chức GitHub cần duyệt trước khi chọn được repository.");
            } else {
              toast.success("Đã cài ứng dụng UTask trên GitHub");
            }
            navigate(takeGitHubReturnPath(SETTINGS_PATH), { replace: true });
          },
        },
      );
      return;
    }
    consent.mutate(
      { code: code as string, state: state as string },
      {
        onSuccess: () => {
          toast.success("Đã kết nối tài khoản GitHub");
          // Xóa đường dẫn quay lại còn sót từ lần cài ứng dụng bỏ dở.
          takeGitHubReturnPath(SETTINGS_PATH);
          navigate(SETTINGS_PATH, { replace: true });
        },
      },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ gửi đúng một lần cho bộ tham số này
  }, [ready]);

  const error = consent.error ?? installation.error;
  const failure = denied
    ? "Bạn đã từ chối cấp quyền trên GitHub nên chưa hoàn tất."
    : !ready
      ? "Liên kết quay về từ GitHub thiếu thông tin. Hãy bắt đầu lại."
      : error
        ? githubErrorMessage(error)
        : null;

  return (
    <div className="page-container space-y-6 px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
      <SettingsHeader />
      {failure ? (
        <EmptyState title="Chưa hoàn tất kết nối GitHub" description={failure} action={<BackToSettings />} />
      ) : (
        <div className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
          <LoaderCircle className="size-4 animate-spin" aria-hidden />
          Đang hoàn tất kết nối với GitHub…
        </div>
      )}
    </div>
  );
}

export function Component() {
  if (!isRealService("integrations")) return <Navigate to={SETTINGS_PATH} replace />;
  return <GitHubCallback />;
}

export default Component;
