import { cn } from "@/lib/utils";

/** Hiển thị biểu tượng UTask chuẩn từ tệp tĩnh công khai cho header điều hướng và đăng nhập. */
export function UTaskLogo({ className }: Readonly<{ className?: string }>) {
  return (
    <img
      src="/UTask.png"
      alt=""
      aria-hidden="true"
      className={cn("shrink-0 object-cover select-none", className)}
    />
  );
}
