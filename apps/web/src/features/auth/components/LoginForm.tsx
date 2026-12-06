import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Eye, EyeOff, Layers3, Loader2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/features/auth/AuthProvider";
import { googleLoginErrorMessage, loginErrorMessage } from "@/features/auth/errorMessages";
import { googleRedirectUri, rememberGoogleReturnTo } from "@/features/auth/googleOAuth";
import { readLoginNotice, resolveLoginTarget } from "@/features/auth/utils";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import { ApiError } from "@/lib/api/errors";
import { startGoogleOAuth } from "@/lib/api/identity/endpoints";

const loginSchema = z.object({
  email: z.email("Nhập địa chỉ email hợp lệ."),
  password: z.string().min(1, "Nhập mật khẩu."),
});

type LoginValues = z.infer<typeof loginSchema>;

export function LoginForm() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [showPassword, setShowPassword] = useState(false);
  const notice = readLoginNotice(location.state);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [googlePending, setGooglePending] = useState(false);
  const client = useApiClient();
  const form = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  async function submit(values: LoginValues) {
    setSubmitError(null);
    try {
      const user = await auth.login(values);
      // A valid internal returnTo wins; otherwise land on the account's home.
      // Access to the target is still checked by its own route and server.
      navigate(resolveLoginTarget(location.state, user), { replace: true });
    } catch (error) {
      if (error instanceof ApiError) {
        setSubmitError(loginErrorMessage(error));
        return;
      }
      setSubmitError("Không thể đăng nhập. Vui lòng thử lại.");
    }
  }

  /** Backend tắt đăng nhập Google thì `start` trả 404; khi đó chỉ báo chưa bật, không ẩn nút theo môi trường. */
  async function continueWithGoogle() {
    setSubmitError(null);
    setGooglePending(true);
    try {
      const authorizationUrl = await startGoogleOAuth(client, googleRedirectUri());
      rememberGoogleReturnTo(
        location.state && typeof location.state === "object" && "returnTo" in location.state
          ? location.state.returnTo
          : null,
      );
      window.location.assign(authorizationUrl);
    } catch (error) {
      setSubmitError(
        error instanceof ApiError ? googleLoginErrorMessage(error) : "Không thể đăng nhập bằng Google. Hãy thử lại.",
      );
      setGooglePending(false);
    }
  }

  return (
    <section className="flex w-full max-w-[400px] flex-col" aria-labelledby="login-title">
      <div className="mb-8 short:mb-4 flex flex-col items-center text-center">
        <div className="mb-4 short:mb-2 grid size-12 short:size-9 place-items-center rounded-lg bg-primary text-primary-foreground">
          <Layers3 className="size-7 short:size-5" aria-hidden="true" />
        </div>
        <h1 id="login-title" className="mb-2 short:mb-1 text-2xl short:text-xl font-semibold leading-tight tracking-tight">
          Đăng nhập vào UTask
        </h1>
        <p className="text-sm leading-relaxed text-muted-foreground">
          Nền tảng quản lý đồ án CNTT tích hợp Scrum &amp; GitHub
        </p>
      </div>

      <div className="flex flex-col gap-3 short:gap-2">
        <Button
          type="button"
          variant="outline"
          className="h-11 short:h-9 w-full rounded-lg border-[#c8c4be] bg-white text-sm text-[#1a1c1c] shadow-none"
          onClick={() => void continueWithGoogle()}
          disabled={googlePending || form.formState.isSubmitting}
        >
          <svg className="size-4" viewBox="0 0 24 24" aria-hidden="true">
            <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
            <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
            <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" />
            <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" />
          </svg>
          Tiếp tục với Google
        </Button>
      </div>

      <div className="relative my-6 short:my-3 flex items-center">
        <div className="flex-grow border-t border-[#e5e3df]" />
        <span className="mx-3 flex-shrink-0 bg-[#faf9f8] px-1 text-xs text-muted-foreground">
          hoặc đăng nhập bằng email
        </span>
        <div className="flex-grow border-t border-[#e5e3df]" />
      </div>

      {notice ? (
        <Alert className="mb-4 bg-white" role="status">
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      ) : null}

      {submitError ? (
        <Alert className="mb-4 border-destructive/30 bg-white" variant="destructive">
          <AlertDescription>{submitError}</AlertDescription>
        </Alert>
      ) : null}

      <Form {...form}>
        <form className="space-y-4 short:space-y-3" onSubmit={form.handleSubmit(submit)} noValidate>
          <FormField
            control={form.control}
            name="email"
            render={({ field }) => (
              <FormItem>
                <FormLabel className="text-[13px] font-semibold text-[#1a1c1c]">Email trường học</FormLabel>
                <FormControl>
                  <Input
                    className="h-11 short:h-9 rounded-lg border-[#c8c4be] bg-white px-3.5 shadow-none"
                    autoComplete="email"
                    inputMode="email"
                    placeholder="masv@st.edu.vn hoặc giangvien@edu.vn"
                    {...field}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="password"
            render={({ field }) => (
              <FormItem>
                <FormLabel className="text-[13px] font-semibold text-[#1a1c1c]">Mật khẩu</FormLabel>
                <div className="relative">
                  <FormControl>
                    <Input
                      className="h-11 short:h-9 rounded-lg border-[#c8c4be] bg-white px-3.5 pr-11 shadow-none"
                      autoComplete="current-password"
                      placeholder="Nhập mật khẩu học vụ"
                      type={showPassword ? "text" : "password"}
                      {...field}
                    />
                  </FormControl>
                  <Button
                    className="absolute right-1 top-1 size-9 short:top-0 text-muted-foreground hover:bg-transparent hover:text-foreground"
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                    onClick={() => setShowPassword((visible) => !visible)}
                  >
                    {showPassword ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
                  </Button>
                </div>
                <FormMessage />
              </FormItem>
            )}
          />

          <div className="flex items-center justify-between gap-4 pt-1 short:pt-0">
            {/* <span className="flex items-center gap-1.5 text-[13px] text-[#484649]">
              <ShieldCheck className="size-4 text-primary" aria-hidden="true" />
              Phiên đăng nhập an toàn
            </span> */}
            <Link className="shrink-0 text-[13px] font-medium text-primary hover:underline" to="/forgot-password">
              Quên mật khẩu?
            </Link>
          </div>

          <div className="pt-2 short:pt-1">
            <Button className="h-11 short:h-9 w-full rounded-lg font-semibold" type="submit" disabled={form.formState.isSubmitting}>
              {form.formState.isSubmitting ? <Loader2 className="animate-spin" aria-hidden="true" /> : null}
              {form.formState.isSubmitting ? "Đang đăng nhập" : "Đăng nhập"}
              {!form.formState.isSubmitting ? <ArrowRight aria-hidden="true" /> : null}
            </Button>
          </div>
        </form>
      </Form>

      <p className="mt-6 text-center text-[13px] text-muted-foreground">
        Chưa có tài khoản?{" "}
        <Link className="font-medium text-primary hover:underline" to="/register">Đăng ký</Link>
      </p>
    </section>
  );
}
