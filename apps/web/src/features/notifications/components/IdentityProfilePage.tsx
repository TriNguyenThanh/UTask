import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Lock, Save } from "lucide-react";

import { ErrorState } from "@/components/feedback/ErrorState";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { FieldError } from "@/features/notifications/components/FieldError";
import { SettingsHeader } from "@/features/notifications/components/SettingsHeader";
import { initialsOf, ProfileSkeleton } from "@/features/notifications/components/SettingsProfilePage";
import { ApiError } from "@/lib/api/errors";
import type { CurrentUserDto, ProfilePatchDto } from "@/lib/api/identity/dto";
import { useMe, usePatchMe } from "@/lib/query/identityHooks";

interface ProfileForm {
  student_id: string;
  last_name: string;
  first_name: string;
  phone_number: string;
  academic_year: string;
  faculty: string;
  bio: string;
  timezone: string;
}

const FIELDS = [
  "student_id",
  "last_name",
  "first_name",
  "phone_number",
  "academic_year",
  "faculty",
  "bio",
  "timezone",
] as const satisfies readonly (keyof ProfileForm)[];

export function formFromUser(user: CurrentUserDto): ProfileForm {
  return {
    student_id: user.student_id ?? "",
    last_name: user.last_name,
    first_name: user.first_name,
    phone_number: user.phone_number ?? "",
    academic_year: user.academic_year ?? "",
    faculty: user.faculty ?? "",
    bio: user.bio ?? "",
    timezone: user.timezone,
  };
}

/** Chỉ gửi trường đã đổi; trường tùy chọn để trống gửi `null` để xóa giá trị. */
export function buildPatch(user: CurrentUserDto, form: ProfileForm): ProfilePatchDto {
  const original = formFromUser(user);
  const patch: ProfilePatchDto = {};
  for (const field of FIELDS) {
    const value = field === "student_id" ? form[field].trim().toUpperCase() : form[field].trim();
    if (value === original[field]) {
      continue;
    }
    const nullable =
      field === "student_id" ||
      field === "phone_number" ||
      field === "academic_year" ||
      field === "faculty" ||
      field === "bio";
    Object.assign(patch, { [field]: nullable && value === "" ? null : value });
  }
  return patch;
}

function ProfileInputField({
  id,
  label,
  value,
  errors,
  onChange,
  type,
  placeholder,
  maxLength,
  autoComplete,
  helperText,
}: Readonly<{
  id: string;
  label: string;
  value: string;
  errors?: string[];
  onChange: (value: string) => void;
  type?: string;
  placeholder?: string;
  maxLength?: number;
  autoComplete?: string;
  helperText?: string;
}>) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        type={type}
        value={value}
        placeholder={placeholder}
        maxLength={maxLength}
        autoComplete={autoComplete}
        aria-invalid={errors ? true : undefined}
        onChange={(event) => onChange(event.target.value)}
      />
      {helperText ? <p className="text-xs text-muted-foreground">{helperText}</p> : null}
      <FieldError messages={errors} />
    </div>
  );
}

function ReadOnlyProfileField({
  id,
  label,
  value,
  type,
}: Readonly<{ id: string; label: string; value: string; type?: string }>) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id} className="flex items-center gap-1.5">
        {label}
        <Lock className="size-3.5 text-muted-foreground" aria-hidden />
      </Label>
      <Input id={id} type={type} value={value} readOnly className="cursor-not-allowed" />
    </div>
  );
}

function ProfileFormSection({
  user,
  form,
  fieldErrors,
  dirty,
  isPending,
  onSetField,
  onReset,
  onSubmit,
}: Readonly<{
  user: CurrentUserDto;
  form: ProfileForm;
  fieldErrors: Partial<Record<string, string[]>>;
  dirty: boolean;
  isPending: boolean;
  onSetField: (field: keyof ProfileForm, value: string) => void;
  onReset: () => void;
  onSubmit: (event: React.FormEvent<HTMLFormElement>) => void;
}>) {
  return (
    <section aria-labelledby="profile-section-title" className="space-y-6 short:space-y-3">
      <header className="space-y-1">
        <h2 id="profile-section-title" className="text-lg font-semibold">
          Thông tin tài khoản
        </h2>
        <p className="text-sm text-muted-foreground">
          Email và tên đăng nhập chỉ đọc. MSSV tự khai được chuẩn hóa chữ hoa và không được trùng.
        </p>
      </header>

      <div className="flex flex-col items-start gap-5 border-y py-4 short:py-2 sm:flex-row sm:items-center">
        <div
          className="flex size-16 short:size-10 shrink-0 items-center justify-center rounded-full bg-secondary text-xl font-bold text-primary"
          aria-hidden
        >
          {initialsOf(user.display_name || `${user.last_name} ${user.first_name}`)}
        </div>
        <p className="flex-1 text-sm text-muted-foreground">
          Ảnh đại diện sử dụng chữ cái đầu họ và tên. Tải ảnh sẽ khả dụng khi backend hỗ trợ.
        </p>
      </div>

      <form className="grid grid-cols-1 gap-x-8 gap-y-6 short:gap-y-3 md:grid-cols-2" onSubmit={onSubmit}>
        <ProfileInputField
          id="profile-student-id"
          label="Mã số sinh viên (MSSV)"
          value={form.student_id}
          placeholder="Chưa có MSSV"
          maxLength={50}
          autoComplete="off"
          errors={fieldErrors.student_id}
          helperText="MSSV chưa được đối chiếu với dữ liệu học vụ. Để trống để xóa."
          onChange={(value) => onSetField("student_id", value)}
        />
        <ReadOnlyProfileField id="profile-email" label="Email" type="email" value={user.email} />
        <ReadOnlyProfileField id="profile-username" label="Tên đăng nhập" value={user.username} />
        <ProfileInputField
          id="profile-last-name"
          label="Họ và tên đệm"
          value={form.last_name}
          errors={fieldErrors.last_name}
          onChange={(value) => onSetField("last_name", value)}
        />
        <ProfileInputField
          id="profile-first-name"
          label="Tên"
          value={form.first_name}
          errors={fieldErrors.first_name}
          onChange={(value) => onSetField("first_name", value)}
        />
        <ProfileInputField
          id="profile-phone"
          label="Số điện thoại"
          type="tel"
          value={form.phone_number}
          errors={fieldErrors.phone_number}
          onChange={(value) => onSetField("phone_number", value)}
        />
        <ProfileInputField
          id="profile-academic-year"
          label="Khóa"
          value={form.academic_year}
          errors={fieldErrors.academic_year}
          onChange={(value) => onSetField("academic_year", value)}
        />
        <ProfileInputField
          id="profile-faculty"
          label="Khoa / Viện"
          value={form.faculty}
          errors={fieldErrors.faculty}
          onChange={(value) => onSetField("faculty", value)}
        />
        <ProfileInputField
          id="profile-timezone"
          label="Múi giờ"
          value={form.timezone}
          errors={fieldErrors.timezone}
          onChange={(value) => onSetField("timezone", value)}
        />

        <div className="space-y-1.5 md:col-span-2">
          <Label htmlFor="profile-bio">Giới thiệu</Label>
          <Textarea
            id="profile-bio"
            value={form.bio}
            onChange={(event) => onSetField("bio", event.target.value)}
            aria-invalid={fieldErrors.bio ? true : undefined}
          />
          <FieldError messages={fieldErrors.bio} />
        </div>

        <div className="flex flex-col justify-end gap-4 border-t pt-4 md:col-span-2 md:flex-row md:items-center">
          <div className="flex items-center gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={onReset}
              disabled={!dirty}
            >
              Hủy thay đổi
            </Button>
            <Button type="submit" disabled={!dirty || isPending}>
              <Save className="size-4" aria-hidden />
              Lưu thông tin hồ sơ
            </Button>
          </div>
        </div>
      </form>
    </section>
  );
}

export function IdentityProfilePage() {
  const meQuery = useMe();
  const patchMe = usePatchMe();
  const user = meQuery.data;
  const [form, setForm] = useState<ProfileForm | null>(null);

  // Nạp lại form mỗi khi máy chủ trả hồ sơ mới (lần đầu, sau khi lưu).
  useEffect(() => {
    if (user) {
      setForm(formFromUser(user));
    }
  }, [user]);

  const patch = user && form ? buildPatch(user, form) : {};
  const dirty = Object.keys(patch).length > 0;
  const fieldErrors = patchMe.error instanceof ApiError ? patchMe.error.fieldErrors : {};

  function setField(field: keyof ProfileForm, value: string) {
    setForm((current) => (current === null ? current : { ...current, [field]: value }));
  }

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!dirty) {
      return;
    }
    patchMe.mutate(patch, {
      onSuccess: () => toast.success("Đã lưu thông tin hồ sơ"),
      onError: (error) => {
        // Lỗi theo trường đã hiện ngay dưới ô nhập; chỉ báo thêm khi không có trường nào.
        if (!(error instanceof ApiError) || Object.keys(error.fieldErrors).length === 0) {
          toast.error(error.message || "Không thể lưu hồ sơ. Vui lòng thử lại.");
        }
      },
    });
  }

  if (meQuery.isError) {
    return (
      <div className="page-container space-y-6 px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
        <SettingsHeader />
        <ErrorState error={meQuery.error} onRetry={() => meQuery.refetch()} />
      </div>
    );
  }

  return (
    <div className="page-container space-y-8 short:space-y-4 px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
      <SettingsHeader />

      {meQuery.isPending || !user || !form ? (
        <ProfileSkeleton />
      ) : (
        <ProfileFormSection
          user={user}
          form={form}
          fieldErrors={fieldErrors}
          dirty={dirty}
          isPending={patchMe.isPending}
          onSetField={setField}
          onReset={() => setForm(formFromUser(user))}
          onSubmit={handleSubmit}
        />
      )}
    </div>
  );
}
