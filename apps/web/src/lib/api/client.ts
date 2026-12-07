import { z } from "zod";

import { ApiError, parseApiErrorMetadata, type FieldErrors } from "@/lib/api/errors";

export interface ApiClientOptions {
  baseUrl: string;
  getAccessToken: () => string | null;
  onUnauthorized: () => void;
  /**
   * Gọi khi 401 với `failedToken`. Trả token mới để thử lại đúng một lần, `null` khi
   * phiên đã hết (→ `onUnauthorized`). Ném lỗi khi lỗi tạm thời: giữ phiên, báo lỗi gốc.
   */
  refreshSession?: (failedToken: string) => Promise<string | null>;
}

export interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  /** Gửi header `Idempotency-Key` (bắt buộc với POST/PATCH của Classroom và Work). */
  idempotencyKey?: string;
}

export interface ApiEnvelopeResult<T, M> {
  data: T;
  meta: M | null;
  message: string;
}

export interface ApiClient {
  /** Trả body thô; dùng cho API mock cũ không có envelope. */
  request<T>(path: string, options?: ApiRequestOptions): Promise<T>;
  /** Mở body stream với cùng cơ chế Bearer/làm mới phiên như request. */
  stream(path: string, options?: ApiRequestOptions): Promise<Response>;
  /** Dùng cho API thật: kiểm envelope `{success, message, data, meta, error}`. */
  requestEnvelope<T, M = unknown>(path: string, options?: ApiRequestOptions): Promise<ApiEnvelopeResult<T, M>>;
}

const NETWORK_ERROR_MESSAGE = "Không thể kết nối đến máy chủ.";
const FALLBACK_ERROR_MESSAGE = "Yêu cầu không thành công.";
const MALFORMED_RESPONSE_MESSAGE = "Phản hồi máy chủ không đúng định dạng.";

const errorEnvelopeSchema = z.object({
  success: z.literal(false).optional(),
  message: z.string().optional(),
  error: z.looseObject({ code: z.string(), message: z.string().optional() }),
});
const successEnvelopeSchema = z.object({
  success: z.literal(true),
  message: z.string().optional(),
  data: z.unknown(),
  meta: z.unknown().optional(),
});
/** Lỗi kiểu cũ (DRF/MSW): `{detail}`, `{non_field_errors}`, `{field: string[]}`. */
const legacyErrorSchema = z.record(z.string(), z.unknown());

function normalizeFieldErrors(payload: Record<string, unknown>): FieldErrors {
  const fieldErrors: FieldErrors = {};

  for (const [field, value] of Object.entries(payload)) {
    if (field === "detail" || field === "non_field_errors") {
      continue;
    }

    if (Array.isArray(value) && value.every((item) => typeof item === "string")) {
      fieldErrors[field] = value;
    }
  }

  return fieldErrors;
}

function parseEnvelopeError(payload: unknown) {
  const parsed = errorEnvelopeSchema.safeParse(payload);
  if (!parsed.success) return null;
  return { code: parsed.data.error.code, ...parseApiErrorMetadata(parsed.data.error) };
}

function messageFromEnvelope(payload: unknown): string | null {
  const envelope = errorEnvelopeSchema.safeParse(payload);
  if (!envelope.success) return null;
  // Envelope Work/Classroom: `message` ở cấp ngoài; AI Service: `error.message`.
  const outer = envelope.data.message;
  if (outer?.trim()) return outer;
  const inner = envelope.data.error.message;
  return inner?.trim() ? inner : null;
}

function messageFromLegacy(payload: unknown): string | null {
  const legacy = legacyErrorSchema.safeParse(payload);
  if (!legacy.success) return null;
  const { detail, non_field_errors: nonFieldErrors } = legacy.data;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (!Array.isArray(nonFieldErrors)) return null;
  const first = nonFieldErrors.find((item) => typeof item === "string");
  return typeof first === "string" ? first : null;
}

function messageFromPayload(payload: unknown, status: number): string {
  if (typeof payload === "string" && payload.trim()) {
    return payload;
  }

  const extracted = messageFromEnvelope(payload) ?? messageFromLegacy(payload);
  if (extracted !== null) {
    return extracted;
  }

  if (status === 403) {
    return "Bạn không có quyền thực hiện thao tác này.";
  }
  if (status === 404) {
    return "Không tìm thấy dữ liệu yêu cầu.";
  }
  return FALLBACK_ERROR_MESSAGE;
}

export function parseRetryAfter(response: Response): number | null {
  const raw = response.headers.get("retry-after");
  if (!raw || !/^\d+$/.test(raw.trim())) {
    return null;
  }
  return Number.parseInt(raw, 10);
}

async function parseResponseBody(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) {
    return undefined;
  }

  try {
    return JSON.parse(text) as unknown;
  } catch {
    return text;
  }
}

function buildRequestInit(
  options: Omit<ApiRequestOptions, "idempotencyKey">,
  accessToken: string | null,
  idempotencyKey: string | undefined,
  streaming: boolean,
): RequestInit {
  const headers = new Headers(options.headers);
  headers.set("Accept", streaming ? "text/event-stream" : "application/json");

  let body: BodyInit | undefined;
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }
  if (idempotencyKey) {
    headers.set("Idempotency-Key", idempotencyKey);
  }

  return {
    ...options,
    body,
    headers,
    credentials: "include",
  };
}

async function fetchResponse(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, init);
  } catch (error) {
    if (init.signal?.aborted) {
      throw init.signal.reason ?? error;
    }
    throw new ApiError({ status: 0, message: NETWORK_ERROR_MESSAGE });
  }
}

function buildApiError(response: Response, payload: unknown): ApiError {
  const requestId = response.headers.get("x-request-id") ?? undefined;
  const envelopeError = parseEnvelopeError(payload);
  const legacy = legacyErrorSchema.safeParse(payload);
  const legacyFieldErrors = legacy.success ? normalizeFieldErrors(legacy.data) : {};
  const fieldErrors = envelopeError ? envelopeError.fieldErrors : legacyFieldErrors;

  return new ApiError({
    status: response.status,
    message: messageFromPayload(payload, response.status),
    fieldErrors,
    requestId: requestId ?? envelopeError?.requestId,
    reason: envelopeError?.reason,
    retryable: envelopeError?.retryable,
    code: envelopeError?.code,
    details: envelopeError?.details,
    retryAfterSeconds: parseRetryAfter(response) ?? envelopeError?.retryAfterSeconds,
  });
}

async function readSuccessResult(
  response: Response,
  streaming: boolean,
): Promise<{ status: number; payload: unknown; response?: Response }> {
  if (streaming) {
    return { status: response.status, payload: undefined, response };
  }
  const payload = response.status === 204 ? undefined : await parseResponseBody(response);
  return { status: response.status, payload };
}

async function tryRefreshToken(
  refreshSession: (failedToken: string) => Promise<string | null>,
  accessToken: string,
): Promise<string | null | undefined> {
  try {
    return await refreshSession(accessToken);
  } catch {
    return undefined;
  }
}

export function createApiClient({
  baseUrl,
  getAccessToken,
  onUnauthorized,
  refreshSession,
}: ApiClientOptions): ApiClient {
  const normalizedBaseUrl = baseUrl.replace(/\/$/, "");
  let lastUnauthorizedToken: string | null = null;

  async function resolveRefreshToken(
    accessToken: string,
    isRetry: boolean,
    apiError: ApiError,
  ): Promise<string> {
    // Mỗi request chỉ thử làm mới phiên một lần; lần thử lại vẫn 401 thì coi như hết phiên.
    if (refreshSession && !isRetry) {
      const freshToken = await tryRefreshToken(refreshSession, accessToken);
      if (freshToken === undefined) throw apiError;
      if (freshToken) return freshToken;
    }
    if (lastUnauthorizedToken !== accessToken) {
      lastUnauthorizedToken = accessToken;
      onUnauthorized();
    }
    throw apiError;
  }

  async function execute(
    path: string,
    { idempotencyKey, ...options }: ApiRequestOptions,
    retryToken?: string,
    streaming = false,
  ): Promise<{ status: number; payload: unknown; response?: Response }> {
    const accessToken = retryToken ?? getAccessToken();
    const normalizedPath = path.startsWith("/") ? path : `/${path}`;
    const init = buildRequestInit(options, accessToken, idempotencyKey, streaming);
    const response = await fetchResponse(`${normalizedBaseUrl}${normalizedPath}`, init);

    if (response.ok) {
      if (accessToken && lastUnauthorizedToken !== accessToken) {
        lastUnauthorizedToken = null;
      }
      return readSuccessResult(response, streaming);
    }

    const payload = await parseResponseBody(response);
    const apiError = buildApiError(response, payload);

    if (response.status === 401 && accessToken) {
      const freshToken = await resolveRefreshToken(accessToken, retryToken !== undefined, apiError);
      return execute(path, { ...options, idempotencyKey }, freshToken, streaming);
    }

    throw apiError;
  }

  return {
    async stream(path: string, options: ApiRequestOptions = {}) {
      const { response } = await execute(path, options, undefined, true);
      return response!;
    },

    async request<T>(path: string, options: ApiRequestOptions = {}) {
      const { status, payload } = await execute(path, options);
      return (status === 204 ? undefined : payload) as T;
    },

    async requestEnvelope<T, M = unknown>(path: string, options: ApiRequestOptions = {}) {
      const { status, payload } = await execute(path, options);

      // 204 không có body để kiểm: không phải phản hồi sai định dạng.
      if (status === 204) {
        return { data: undefined as T, meta: null, message: "" };
      }
      const envelope = successEnvelopeSchema.safeParse(payload);
      if (!envelope.success) {
        throw new ApiError({ status, message: MALFORMED_RESPONSE_MESSAGE });
      }

      return {
        data: envelope.data.data as T,
        meta: (envelope.data.meta ?? null) as M | null,
        message: envelope.data.message ?? "",
      };
    },
  };
}
