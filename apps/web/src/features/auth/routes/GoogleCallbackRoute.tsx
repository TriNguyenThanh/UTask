import { Loader2, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";

import { AuthLayout } from "@/app/layouts/AuthLayout";
import { useAuth } from "@/features/auth/AuthProvider";
import { AuthStatusCard } from "@/features/auth/components/AuthStatusCard";
import { googleLoginErrorMessage } from "@/features/auth/errorMessages";
import { googleRedirectUri, takeGoogleReturnTo } from "@/features/auth/googleOAuth";
import { resolveLoginTarget } from "@/features/auth/utils";
import { ApiError } from "@/lib/api/errors";

const CANCELLED_MESSAGE = "Bạn đã hủy đăng nhập bằng Google hoặc Google không cho phép đăng nhập.";
const GENERIC_MESSAGE = "Không thể đăng nhập bằng Google. Hãy thử lại.";

/** Trang Google chuyển về. `code` chỉ dùng được một lần nên chỉ gửi lên backend đúng một lần. */
export function Component() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const code = searchParams.get("code");
  const state = searchParams.get("state");
  const denied = searchParams.get("error") !== null;
  const submitted = useRef(false);
  const [failure, setFailure] = useState<string | null>(
    denied ? CANCELLED_MESSAGE : code && state ? null : GENERIC_MESSAGE,
  );

  useEffect(() => {
    if (submitted.current || failure !== null || !code || !state || auth.status === "authenticated") {
      return;
    }
    submitted.current = true;
    auth
      .loginWithGoogle({ code, state, redirect_uri: googleRedirectUri() })
      .then((user) => navigate(resolveLoginTarget(takeGoogleReturnTo(), user), { replace: true }))
      .catch((error: unknown) => {
        takeGoogleReturnTo();
        setFailure(error instanceof ApiError ? googleLoginErrorMessage(error) : GENERIC_MESSAGE);
      });
    // `auth` đổi sau khi đăng nhập xong; hiệu ứng này chỉ được chạy một lần cho mỗi `code`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code, state]);

  if (auth.status === "authenticated" && failure === null && !submitted.current) {
    return <Navigate to={resolveLoginTarget(location.state, auth.user)} replace />;
  }

  return (
    <AuthLayout>
      {failure ? (
        <AuthStatusCard
          icon={TriangleAlert}
          title="Đăng nhập Google không thành công"
          actions={<Link className="text-primary hover:underline" to="/login">Quay lại đăng nhập</Link>}
        >
          {failure}
        </AuthStatusCard>
      ) : (
        <AuthStatusCard icon={Loader2} title="Đang đăng nhập bằng Google">
          Vui lòng chờ trong giây lát.
        </AuthStatusCard>
      )}
    </AuthLayout>
  );
}
