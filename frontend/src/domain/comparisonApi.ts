import type { ComparisonRequest } from "./comparisonRequest";
import type { PresetComparisonRequest } from "./b2Preset";

export type ComparisonApiErrorKind =
  | "validation"
  | "busy"
  | "timeout"
  | "payload"
  | "content-type"
  | "network"
  | "server"
  | "invalid-response"
  | "unknown";

export interface ApiErrorDetail {
  code: string | null;
  field: string | null;
  message: string;
  details?: unknown;
}

export class ComparisonApiError extends Error {
  readonly kind: ComparisonApiErrorKind;
  readonly status: number | null;
  readonly code: string | null;
  readonly field: string | null;
  readonly details?: unknown;

  constructor(kind: ComparisonApiErrorKind, message: string, options: {
    status?: number | null;
    code?: string | null;
    field?: string | null;
    details?: unknown;
    cause?: unknown;
  } = {}) {
    super(message, { cause: options.cause });
    this.name = "ComparisonApiError";
    this.kind = kind;
    this.status = options.status ?? null;
    this.code = options.code ?? null;
    this.field = options.field ?? null;
    this.details = options.details;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function stringOrNull(value: unknown) {
  return typeof value === "string" && value.length > 0 ? value : null;
}

export function readApiError(body: unknown, status: number): ApiErrorDetail {
  if (isRecord(body) && isRecord(body.error)) {
    const error = body.error;
    return {
      code: stringOrNull(error.code),
      field: stringOrNull(error.field),
      message: stringOrNull(error.message) ?? "后端返回 HTTP " + status,
      details: error.details,
    };
  }
  return {
    code: null,
    field: null,
    message: "后端返回 HTTP " + status,
  };
}

function classifyStatus(status: number): ComparisonApiErrorKind {
  if (status === 422) return "validation";
  if (status === 429) return "busy";
  if (status === 504) return "timeout";
  if (status === 413) return "payload";
  if (status === 415) return "content-type";
  if (status >= 500) return "server";
  return "unknown";
}

export function apiBaseUrl() {
  const configured = import.meta.env.VITE_API_BASE_URL;
  return typeof configured === "string" && configured.trim()
    ? configured.trim().replace(/\/+$/, "")
    : "http://127.0.0.1:8000";
}

export interface ComparisonPostOptions {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
}

export type PresetCatalogLoader = (signal: AbortSignal) => Promise<unknown>;

function resolveBaseUrl(options: ComparisonPostOptions) {
  const base = (options.baseUrl ?? apiBaseUrl()).replace(/\/+$/, "");
  return base;
}

async function requestJson(
  url: string,
  init: Omit<RequestInit, "signal">,
  signal: AbortSignal,
  options: ComparisonPostOptions,
): Promise<unknown> {
  const fetchImpl = options.fetchImpl ?? fetch;
  let response: Response;
  try {
    response = await fetchImpl(url, {
      ...init,
      signal,
    });
  } catch (error) {
    if (signal.aborted) throw error;
    const message = error instanceof Error ? error.message : String(error);
    throw new ComparisonApiError("network", "无法连接后端计算服务：" + message, { cause: error });
  }

  if (!response.ok) {
    let body: unknown = null;
    try {
      const text = await response.text();
      body = text ? JSON.parse(text) : null;
    } catch {
      body = null;
    }
    const detail = readApiError(body, response.status);
    const kind = classifyStatus(response.status);
    const fallback = {
      validation: "参数校验失败",
      busy: "后端正忙，请稍后重试",
      timeout: "计算超时，请缩小规模",
      payload: "请求体过大",
      "content-type": "请求 Content-Type 不正确",
      server: "后端服务异常",
      "invalid-response": "后端响应格式异常",
      network: "无法连接后端",
      unknown: "请求失败",
    }[kind];
    throw new ComparisonApiError(kind, kind === "validation" ? detail.message : (detail.message || fallback), {
      status: response.status,
      code: detail.code,
      field: detail.field,
      details: detail.details,
    });
  }

  try {
    return await response.json();
  } catch (error) {
    throw new ComparisonApiError("invalid-response", "后端响应不是合法 JSON", {
      status: response.status,
      cause: error,
    });
  }
}

/**
 * 正式入口共用的接口传输层。调用方必须显式检查信号与非 2xx 响应，
 * 生产入口不会在这里或上层静默替换成演示数据。
 */
export async function postComparison(
  request: ComparisonRequest,
  signal: AbortSignal,
  options: ComparisonPostOptions = {},
): Promise<unknown> {
  return requestJson(
    resolveBaseUrl(options) + "/api/compare",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    },
    signal,
    options,
  );
}

export async function getPresetCatalog(
  signal: AbortSignal,
  options: ComparisonPostOptions = {},
): Promise<unknown> {
  return requestJson(
    resolveBaseUrl(options) + "/api/presets",
    {},
    signal,
    options,
  );
}

export async function postPresetComparison(
  request: PresetComparisonRequest,
  signal: AbortSignal,
  options: ComparisonPostOptions = {},
): Promise<unknown> {
  return requestJson(
    resolveBaseUrl(options) + "/api/compare/preset",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    },
    signal,
    options,
  );
}
