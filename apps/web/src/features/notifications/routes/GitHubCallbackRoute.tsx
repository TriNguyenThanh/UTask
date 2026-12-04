import { LoaderCircle } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";

import { EmptyState } from "@/components/feedback/EmptyState";
import { Button } from "@/components/ui/button";
import { SettingsHeader } from "@/features/notifications/components/SettingsHeader";
import { githubErrorMessage } from "@/features/notifications/lib/githubAccount";
import { isRealService } from "@/lib/config/services";
import { useCompleteGitHubConsent } from "@/lib/query/integrationHooks";

const SETTINGS_PATH = "/settings/integrations";

function BackToSettings() {
  return (
    <Button asChild size="sm" variant="outline">
      <Link to={SETTINGS_PATH}>Về trang tích hợp</Link>
    </Button>
  );
}

/** GitHub gọi lại đây sau khi người dùng cấp quyền: gửi `code` và `state` cho Integration rồi về trang tích hợp. */
function GitHubCallback() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const complete = useCompleteGitHubConsent();
  const started = useRef(false);
  const code = params.get("code");
  const state = params.get("state");
  const denied = params.get("error");
  const ready = !denied && code !== null && state !== null;

  useEffect(() => {
    // `state` dùng được một lần: StrictMode chạy effect hai lần nên phải chặn gửi lần hai.
    if (!ready || started.current) return;
    started.current = true;
    complete.mutate(
      { code, state },
      {
        onSuccess: () => {
          toast.success("Đã kết nối tài khoản GitHub");
          navigate(SETTINGS_PATH, { replace: true });
        },
      },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ gửi đúng một lần cho cặp code/state này
  }, [ready]);

  const failure = denied
    ? "Bạn đã từ chối cấp quyền trên GitHub nên tài khoản chưa được kết nối."
    : !ready
      ? "Liên kết quay về từ GitHub thiếu thông tin. Hãy bắt đầu kết nối lại."
      : complete.isError
        ? githubErrorMessage(complete.error)
        : null;

  return (
    <div className="page-container space-y-6 px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
      <SettingsHeader />
      {failure ? (
        <EmptyState title="Chưa kết nối được GitHub" description={failure} action={<BackToSettings />} />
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
