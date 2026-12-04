export type RealService = "auth" | "classroom" | "work" | "ai" | "notifications" | "integrations";

const REAL_SERVICES: readonly RealService[] = ["auth", "classroom", "work", "ai", "notifications", "integrations"];

/**
 * Phân tích `VITE_REAL_SERVICES` (danh sách cách nhau bởi dấu phẩy).
 * Giá trị lạ hoặc tổ hợp không dùng được làm lỗi ngay để tránh gõ sai tên mà vẫn chạy mock:
 * - service thật khác `auth` cần `auth` thật, vì token mock không được service thật chấp nhận;
 * - `ai` thật cần `work` thật, vì đề xuất AI được ghi vào Work.
 */
export function parseRealServices(raw: string | undefined): ReadonlySet<RealService> {
  const result = new Set<RealService>();

  for (const token of (raw ?? "").split(",")) {
    const name = token.trim();
    if (!name) {
      continue;
    }
    if (!REAL_SERVICES.includes(name as RealService)) {
      throw new Error(`VITE_REAL_SERVICES chứa giá trị không hợp lệ: ${name}`);
    }
    result.add(name as RealService);
  }

  if (result.size > 0 && !result.has("auth")) {
    throw new Error("VITE_REAL_SERVICES: dùng service thật khác thì phải bật cả auth, vì token mock không dùng được với service thật");
  }
  if (result.has("ai") && !result.has("work")) {
    throw new Error("VITE_REAL_SERVICES: ai thật phải đi cùng work thật, vì đề xuất AI được ghi vào Work");
  }

  return result;
}

/** Đọc env mỗi lần gọi để test dùng được `vi.stubEnv`. */
export function isRealService(service: RealService): boolean {
  return parseRealServices(import.meta.env.VITE_REAL_SERVICES).has(service);
}

/** Nút AI chỉ dùng được khi AI và Work cùng thật hoặc cùng mock; lệch nhau thì đề xuất giả sẽ ghi vào Work thật. */
export function isAiAvailable(): boolean {
  return isRealService("ai") === isRealService("work");
}
