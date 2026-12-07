import { z } from "zod";

/**
 * API error types shared by the HTTP client and the UI layer.
 */

export type FieldErrors = Record<string, string[]>;

export interface ApiErrorDetail {
  field?: string;
  issue: string;
}

export interface ApiErrorInit {
  status: number;
  message: string;
  fieldErrors?: FieldErrors;
  requestId?: string;
  code?: string | null;
  details?: ApiErrorDetail[];
  retryAfterSeconds?: number | null;
  reason?: string | null;
  retryable?: boolean | null;
}

/** HTTP or network error returned by {@link "../api/client" | ApiClient}. */
export class ApiError extends Error {
  /** HTTP status; `0` for network failures. */
  readonly status: number;
  /** Per-field validation errors extracted from the response payload. */
  readonly fieldErrors: FieldErrors;
  /** Server request id from `x-request-id` or the error body, when present. */
  readonly requestId?: string;
  /** Mã lỗi nghiệp vụ trong envelope (`error.code`), `null` khi không có. */
  readonly code: string | null;
  /** Chi tiết lỗi theo envelope (`error.details`). */
  readonly details: ApiErrorDetail[];
  /** Giá trị header `Retry-After` (giây), `null` khi không có. */
  readonly retryAfterSeconds: number | null;
  /** Lý do máy đọc được, chỉ nhận chuỗi đã biết từ metadata lỗi. */
  readonly reason: string | null;
  /** Chỉ nhận boolean từ máy chủ; `null` khi chưa biết có thể thử lại. */
  readonly retryable: boolean | null;

  constructor(init: ApiErrorInit) {
    super(init.message);
    this.name = "ApiError";
    this.status = init.status;
    this.fieldErrors = init.fieldErrors ?? {};
    this.requestId = init.requestId;
    this.code = init.code ?? null;
    this.details = init.details ?? [];
    this.retryAfterSeconds = init.retryAfterSeconds ?? null;
    this.reason = typeof init.reason === "string" ? init.reason : null;
    this.retryable = typeof init.retryable === "boolean" ? init.retryable : null;
  }
}

const detailSchema = z.object({ field: z.string().optional(), issue: z.string() });
const metadataSchema = z.object({
  reason: z.unknown().optional(),
  retryable: z.unknown().optional(),
  request_id: z.unknown().optional(),
  details: z.unknown().optional(),
});

/** Whitelist shared HTTP/SSE metadata; never expose arbitrary detail objects to the UI. */
export function parseApiErrorMetadata(payload: unknown): Pick<
  ApiErrorInit,
  "reason" | "retryable" | "requestId" | "details" | "fieldErrors" | "retryAfterSeconds"
> {
  const parsed = metadataSchema.safeParse(payload);
  const error = parsed.success ? parsed.data : {};
  const bag = z.record(z.string(), z.unknown()).safeParse(error.details);
  const detailReason = bag.success ? bag.data.reason : undefined;
  const reason = typeof error.reason === "string" ? error.reason : detailReason;
  const seconds = bag.success ? bag.data.retry_after_seconds : undefined;
  const details: ApiErrorDetail[] = [];
  const fieldErrors: FieldErrors = {};
  for (const item of Array.isArray(error.details) ? error.details : []) {
    const detail = detailSchema.safeParse(item);
    if (!detail.success) continue;
    const { field, issue } = detail.data;
    details.push(field ? { field, issue } : { issue });
    if (field) fieldErrors[field] = [...(fieldErrors[field] ?? []), issue];
  }
  return {
    reason: typeof reason === "string" ? reason : null,
    retryable: typeof error.retryable === "boolean" ? error.retryable : null,
    requestId: typeof error.request_id === "string" ? error.request_id : undefined,
    retryAfterSeconds: typeof seconds === "number" && Number.isFinite(seconds) && seconds >= 0 ? seconds : null,
    details,
    fieldErrors,
  };
}
