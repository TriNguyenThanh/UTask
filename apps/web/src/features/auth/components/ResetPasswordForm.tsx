import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeft, ArrowRight, CheckCircle2, Eye, EyeOff, Info, RotateCcwKey, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { useForm, type UseFormReturn } from "react-hook-form";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { applyFieldErrors } from "@/features/auth/formErrors";
import { isInvalidResetLink, recoveryErrorMessage } from "@/features/auth/errorMessages";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import { ApiError } from "@/lib/api/errors";
import { confirmPasswordReset } from "@/lib/api/identity/endpoints";
import { cn } from "@/lib/utils";

const emailSchema = z.email();
export const RESET_DONE_NOTICE = "Đặt lại mật khẩu thành công. Hãy đăng nhập bằng mật khẩu mới.";
const resetPasswordSchema = z.object({
  // Luật độ mạnh đầy đủ do backend quyết định; ở đây chỉ chặn lỗi hiển nhiên.
  password: z.string().min(8, "Mật khẩu phải có ít nhất 8 ký tự."),
  confirmPassword: z.string().min(1, "Nhập lại mật khẩu mới."),
}).refine(({ password, confirmPassword }) => password === confirmPassword, {
  message: "Mật khẩu xác nhận không trùng khớp.",
  path: ["confirmPassword"],
});

const STRENGTH_BARS = [0, 1, 2] as const;

type ResetPasswordValues = z.infer<typeof resetPasswordSchema>;

function evaluatePasswordStrength(password: string) {
  const score = [
    password.length >= 8,
    /[A-Z]/.test(password),
    /[a-z]/.test(password),
    /\d/.test(password),
  ].filter(Boolean).length;
  if (password.length === 0) {
    return { score, activeBars: 0, label: "Chưa nhập", color: "bg-red-500" };
  }
  if (score === 4) {
    return { score, activeBars: 3, label: "Mạnh", color: "bg-emerald-500" };
  }
  if (score >= 2) {
    return { score, activeBars: 2, label: "Trung bình", color: "bg-amber-500" };
  }
  return { score, activeBars: 1, label: "Yếu", color: "bg-red-500" };
}

function PasswordStrengthMeter({ password }: Readonly<{ password: string }>) {
  const { score, activeBars, label, color } = evaluatePasswordStrength(password);
  return (
    <div
      className="mt-2.5"
      role="meter"
      aria-label={`Độ mạnh mật khẩu: ${label}`}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={score * 25}
    >
      <div className="mb-1.5 grid grid-cols-3 gap-1.5">
        {STRENGTH_BARS.map((bar) => (
          <span
            key={bar}
            className={cn("h-[3px] rounded-full", bar < activeBars ? color : "bg-[#e7e5e0]")}
          />
        ))}
      </div>
      <div className="flex items-center justify-between gap-3 text-xs">
        <span className={cn("flex items-center gap-1 font-medium", score === 4 ? "text-emerald-600" : "text-muted-foreground") }>
          {score === 4 ? <CheckCircle2 className="size-3.5" aria-hidden="true" /> : null}
          Độ mạnh: {label}
        </span>
        <span className="text-[11px] text-[#938f9f]">{score * 25}% tiêu chuẩn bảo mật</span>
      </div>
    </div>
  );
}

function PasswordVisibilityToggle({
  visible,
  label,
  onToggle,
}: Readonly<{ visible: boolean; label: string; onToggle: () => void }>) {
  return (
    <Button
      className="absolute right-1 top-1 size-9 text-muted-foreground hover:bg-transparent hover:text-foreground"
      type="button"
      variant="ghost"
      size="icon"
      aria-label={label}
      onClick={onToggle}
    >
      {visible ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
    </Button>
  );
}

function handleResetSubmitError(
  form: UseFormReturn<ResetPasswordValues>,
  error: unknown,
  callbacks: { onInvalidLink: () => void; onSubmitError: (message: string) => void },
) {
  if (!(error instanceof ApiError)) {
    callbacks.onSubmitError("Không thể đặt lại mật khẩu. Vui lòng thử lại.");
    return;
  }
  if (isInvalidResetLink(error)) {
    callbacks.onInvalidLink();
    return;
  }
  const shown = applyFieldErrors(form, error, { new_password1: "password", new_password2: "confirmPassword" });
  if (!shown) {
    callbacks.onSubmitError(recoveryErrorMessage(error));
  }
}

export function ResetPasswordForm({ uid, token }: { uid: string; token: string }) {
  const client = useApiClient();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [linkInvalid, setLinkInvalid] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmation, setShowConfirmation] = useState(false);
  const form = useForm<ResetPasswordValues>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: { password: "", confirmPassword: "" },
  });
  const password = form.watch("password");
  const confirmation = form.watch("confirmPassword");
  const requestedEmail = searchParams.get("email");
  const accountLabel = requestedEmail && emailSchema.safeParse(requestedEmail).success
    ? requestedEmail
    : "Email trường học";

  async function submit(values: ResetPasswordValues) {
    setSubmitError(null);
    setLinkInvalid(false);
    try {
      await confirmPasswordReset(client, {
        uid,
        token,
        new_password1: values.password,
        new_password2: values.confirmPassword,
      });
      navigate("/login", { replace: true, state: { notice: RESET_DONE_NOTICE } });
    } catch (error) {
      handleResetSubmitError(form, error, {
        onInvalidLink: () => setLinkInvalid(true),
        onSubmitError: setSubmitError,
      });
    }
  }

  return (
    <section className="w-full max-w-[400px]" aria-labelledby="reset-password-title">
      <Link className="group mb-6 inline-flex items-center gap-1.5 text-[13px] font-medium text-primary hover:text-[#4837c4]" to="/login">
        <ArrowLeft className="size-4 transition-transform group-hover:-translate-x-0.5" aria-hidden="true" />
        Quay lại đăng nhập
      </Link>

      <div className="mb-8">
        <div className="mb-4 grid size-10 place-items-center rounded-lg border border-primary/15 bg-primary-subtle text-primary">
          <RotateCcwKey className="size-[22px]" aria-hidden="true" />
        </div>
        <h1 id="reset-password-title" className="mb-2 text-2xl font-semibold leading-tight tracking-tight">
          Thiết lập mật khẩu mới
        </h1>
        <p className="text-sm leading-relaxed text-muted-foreground">
          Nhập mật khẩu mới tối thiểu 8 ký tự, gồm chữ hoa, chữ thường, chữ số và ký tự đặc biệt.
        </p>
        <div className="mt-3.5 flex items-center gap-2 rounded-md border border-[#e7e5e0] bg-white px-3 py-1.5 text-xs text-muted-foreground">
          <ShieldCheck className="size-4 shrink-0 text-primary" aria-hidden="true" />
          <span>Tài khoản yêu cầu:</span>
          <span className="min-w-0 truncate font-medium text-[#1a1c1c]">{accountLabel}</span>
        </div>
      </div>

      {linkInvalid ? (
        <Alert className="mb-5 border-destructive/30 bg-white" variant="destructive">
          <AlertDescription>
            Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.{" "}
            <Link className="font-medium underline" to="/forgot-password">Yêu cầu liên kết mới</Link>
          </AlertDescription>
        </Alert>
      ) : null}
      {submitError ? (
        <Alert className="mb-5 border-destructive/30 bg-white" variant="destructive">
          <AlertDescription>{submitError}</AlertDescription>
        </Alert>
      ) : null}

      <Form {...form}>
        <form className="space-y-5" onSubmit={form.handleSubmit(submit)} noValidate>
          <FormField
            control={form.control}
            name="password"
            render={({ field }) => (
              <FormItem>
                <FormLabel className="text-[13px] font-semibold text-[#1a1c1c]">Mật khẩu mới</FormLabel>
                <div className="relative">
                  <FormControl>
                    <Input
                      className="h-11 rounded-lg border-[#c8c4be] bg-white px-3.5 pr-11 shadow-none"
                      autoComplete="new-password"
                      placeholder="Nhập mật khẩu mới"
                      type={showPassword ? "text" : "password"}
                      {...field}
                    />
                  </FormControl>
                  <PasswordVisibilityToggle
                    visible={showPassword}
                    label={showPassword ? "Ẩn mật khẩu mới" : "Hiện mật khẩu mới"}
                    onToggle={() => setShowPassword((visible) => !visible)}
                  />
                </div>
                <PasswordStrengthMeter password={password} />
                <FormMessage />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="confirmPassword"
            render={({ field }) => (
              <FormItem>
                <FormLabel className="text-[13px] font-semibold text-[#1a1c1c]">Xác nhận mật khẩu mới</FormLabel>
                <div className="relative">
                  <FormControl>
                    <Input
                      className="h-11 rounded-lg border-[#c8c4be] bg-white px-3.5 pr-11 shadow-none"
                      autoComplete="new-password"
                      placeholder="Nhập lại mật khẩu mới"
                      type={showConfirmation ? "text" : "password"}
                      {...field}
                    />
                  </FormControl>
                  <PasswordVisibilityToggle
                    visible={showConfirmation}
                    label={showConfirmation ? "Ẩn mật khẩu xác nhận" : "Hiện mật khẩu xác nhận"}
                    onToggle={() => setShowConfirmation((visible) => !visible)}
                  />
                </div>
                {confirmation.length > 0 && confirmation === password ? (
                  <p className="flex items-center gap-1 text-[11px] text-emerald-600">
                    <CheckCircle2 className="size-3.5" aria-hidden="true" />
                    Mật khẩu xác nhận trùng khớp
                  </p>
                ) : null}
                <FormMessage />
              </FormItem>
            )}
          />

          <div className="pt-2">
            <Button className="h-11 w-full rounded-lg font-semibold" type="submit" disabled={form.formState.isSubmitting}>
              Cập nhật mật khẩu
              <ArrowRight aria-hidden="true" />
            </Button>
          </div>
        </form>
      </Form>

      <div className="mt-6 flex items-start gap-2.5 rounded-lg border border-[#e7e5e0] bg-white p-3.5 text-xs leading-relaxed text-muted-foreground">
        <Info className="mt-0.5 size-[18px] shrink-0 text-primary" aria-hidden="true" />
        Liên kết khôi phục chỉ dùng được một lần và có thời hạn. Sau khi đặt lại, hãy đăng nhập bằng mật khẩu mới.
      </div>

      <div id="academic-support" className="mt-8 text-center">
        <p className="text-xs text-muted-foreground">
          Cần hỗ trợ kỹ thuật? Liên hệ{" "}
          <strong className="font-medium text-[#1a1c1c]">Quản trị viên khoa</strong>{" "}
          hoặc{" "}
          <strong className="font-medium text-[#1a1c1c]">Phòng Đào tạo</strong>.
        </p>
      </div>
    </section>
  );
}
