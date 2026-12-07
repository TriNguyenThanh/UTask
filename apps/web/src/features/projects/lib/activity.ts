import type { ActivityDto } from "@/lib/api/work/dto";

/**
 * `old_value`/`new_value` là text thô, thường là JSON đã tuần tự hóa. Thử `JSON.parse`; không phải
 * JSON thì trả nguyên văn chuỗi. `null` (không có giá trị) giữ nguyên `null`.
 */
export function parseActivityValue(raw: string | null): unknown {
  if (raw === null) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return raw;
  }
}

const MAX_VALUE_LENGTH = 80;
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const UUID_GLOBAL_RE = /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi;

/** Dạng đọc được của một giá trị đã parse; chuỗi dài bị cắt và UUID thô được che để không lộ ID kỹ thuật. */
export function formatActivityValue(value: unknown): string {
  let text: string;
  if (value === null || value === undefined || value === "") text = "(trống)";
  else if (typeof value === "string") {
    text = UUID_RE.test(value.trim())
      ? "đối tượng liên quan"
      : value.replace(UUID_GLOBAL_RE, "đối tượng liên quan");
  }
  else if (Array.isArray(value)) text = value.length === 0 ? "(trống)" : value.map((item) => formatActivityValue(item)).join(", ");
  else if (typeof value === "object") text = JSON.stringify(value).replace(UUID_GLOBAL_RE, "đối tượng liên quan");
  else text = String(value);
  return text.length > MAX_VALUE_LENGTH ? `${text.slice(0, MAX_VALUE_LENGTH - 1)}…` : text;
}

const FIELD_LABELS: Record<string, string> = {
  title: "tiêu đề",
  description_html: "mô tả",
  acceptance_criteria: "tiêu chí chấp nhận",
  state_id: "trạng thái",
  priority: "độ ưu tiên",
  story_points: "điểm",
  due_date: "hạn chót",
  epic_id: "epic",
  sprint_id: "chu kỳ",
  parent_id: "công việc cha",
  parent_task_id: "công việc cha",
  assignee_ids: "người thực hiện",
  label_ids: "nhãn",
  is_blocked: "trạng thái chặn",
  blocked_reason: "lý do chặn",
  sort_order: "thứ tự",
};

const FIELD_ID_FALLBACK: Record<string, string> = {
  state_id: "trạng thái không xác định",
  epic_id: "epic không xác định",
  sprint_id: "chu kỳ không xác định",
  parent_id: "công việc cha",
  parent_task_id: "công việc cha",
  assignee_ids: "Chưa rõ tên",
  label_ids: "nhãn không xác định",
};

const VERB_LABELS: Record<string, string> = {
  created: "đã tạo",
  deleted: "đã xóa",
  restored: "đã khôi phục",
  archived: "đã lưu trữ",
  unarchived: "đã mở lại",
};

/** Tên hiển thị theo id cho các trường tham chiếu; id không tra được dùng nhãn thay thế an toàn. */
export type ActivityLookup = Partial<Record<string, (id: string) => string | undefined>>;

function resolveIds(
  value: unknown,
  resolve: ((id: string) => string | undefined) | undefined,
  fallback?: string,
): unknown {
  if (typeof value === "string") {
    if (resolve) {
      return resolve(value) ?? fallback ?? (UUID_RE.test(value.trim()) ? "đối tượng liên quan" : value);
    }
    return UUID_RE.test(value.trim()) ? (fallback ?? "đối tượng liên quan") : value;
  }
  if (Array.isArray(value)) return value.map((item) => resolveIds(item, resolve, fallback));
  return value;
}

/** Câu mô tả một dòng lịch sử, không kèm tên người thực hiện. Verb lạ được giữ nguyên để không mất thông tin. */
export function describeActivity(
  activity: Pick<ActivityDto, "verb" | "field" | "old_value" | "new_value">,
  lookup: ActivityLookup = {},
): string {
  const resolve = activity.field ? lookup[activity.field] : undefined;
  const fallback = activity.field ? FIELD_ID_FALLBACK[activity.field] : undefined;
  const field = activity.field ? (FIELD_LABELS[activity.field] ?? activity.field) : null;
  const hasChange = activity.old_value !== null || activity.new_value !== null;

  if (activity.verb === "updated" || (field !== null && hasChange)) {
    const label = field ?? "dữ liệu";
    if (!hasChange) return `đã cập nhật ${label}`;
    const before = formatActivityValue(resolveIds(parseActivityValue(activity.old_value), resolve, fallback));
    const after = formatActivityValue(resolveIds(parseActivityValue(activity.new_value), resolve, fallback));
    return `đã đổi ${label}: ${before} → ${after}`;
  }
  const verb = VERB_LABELS[activity.verb] ?? activity.verb;
  return field ? `${verb} ${field}` : verb;
}
