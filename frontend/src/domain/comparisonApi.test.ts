import { describe, expect, it, vi } from "vitest";
import type { ComparisonRequest } from "./comparisonRequest";
import {
  ComparisonApiError,
  getPresetCatalog,
  postComparison,
  postPresetComparison,
  readApiError,
} from "./comparisonApi";
import type { PresetComparisonRequest } from "./b2Preset";

const request = { marker: "request" } as unknown as ComparisonRequest;

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("POST /api/compare 传输层", () => {
  it("发送 JSON POST、使用指定基址并返回解析后的载荷", async () => {
    const fetchImpl = vi.fn(async () => jsonResponse({ baseline: [], intervention: [] }));
    const controller = new AbortController();
    const result = await postComparison(request, controller.signal, {
      baseUrl: "https://api.example.test/",
      fetchImpl: fetchImpl as unknown as typeof fetch,
    });

    expect(result).toEqual({ baseline: [], intervention: [] });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("https://api.example.test/api/compare");
    expect(init).toMatchObject({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
    });
    expect(JSON.parse(String(init.body))).toEqual(request);
  });

  it("读取 422 错误中的 code、field、message 和 details", () => {
    expect(readApiError({
      error: {
        code: "INVALID_TAX_RATE_ORDER",
        field: "policy.rates.1",
        message: "税率须严格递增",
        details: { bracket: 2 },
      },
    }, 422)).toEqual({
      code: "INVALID_TAX_RATE_ORDER",
      field: "policy.rates.1",
      message: "税率须严格递增",
      details: { bracket: 2 },
    });
    expect(readApiError({ unexpected: true }, 422)).toEqual({
      code: null,
      field: null,
      message: "后端返回 HTTP 422",
    });
  });

  it.each([
    [422, "validation"],
    [429, "busy"],
    [504, "timeout"],
    [413, "payload"],
    [415, "content-type"],
    [500, "server"],
  ] as const)("把 HTTP %i 分类为 %s 并保留后端定位信息", async (status, kind) => {
    const fetchImpl = vi.fn(async () => jsonResponse({
      error: {
        code: "TEST_CODE",
        field: "policy.intensity",
        message: "测试错误",
        details: { limit: 3 },
      },
    }, status));
    const failure = await postComparison(request, new AbortController().signal, {
      fetchImpl: fetchImpl as unknown as typeof fetch,
    }).catch(error => error);

    expect(failure).toBeInstanceOf(ComparisonApiError);
    expect(failure).toMatchObject({
      kind,
      status,
      code: "TEST_CODE",
      field: "policy.intensity",
      message: "测试错误",
      details: { limit: 3 },
    });
  });

  it("网络失败包装为可重试的 network 错误", async () => {
    const networkError = new TypeError("fetch failed");
    const fetchImpl = vi.fn(async () => { throw networkError; });
    await expect(postComparison(request, new AbortController().signal, {
      fetchImpl: fetchImpl as unknown as typeof fetch,
    })).rejects.toMatchObject({
      kind: "network",
      status: null,
      cause: networkError,
    });
  });

  it("请求被取消时保留 AbortError，不伪装成网络故障", async () => {
    const controller = new AbortController();
    controller.abort();
    const abortError = new DOMException("The operation was aborted.", "AbortError");
    const fetchImpl = vi.fn(async () => { throw abortError; });
    await expect(postComparison(request, controller.signal, {
      fetchImpl: fetchImpl as unknown as typeof fetch,
    })).rejects.toBe(abortError);
  });

  it("成功响应不是合法 JSON 时报 invalid-response", async () => {
    const fetchImpl = vi.fn(async () => new Response("not-json", { status: 200 }));
    await expect(postComparison(request, new AbortController().signal, {
      fetchImpl: fetchImpl as unknown as typeof fetch,
    })).rejects.toMatchObject({
      kind: "invalid-response",
      status: 200,
    });
  });
});

describe("B2 工程预设传输层", () => {
  it("GET /api/presets 共用基址、取消信号与 JSON 解析", async () => {
    const fetchImpl = vi.fn(async () => jsonResponse([{ preset_id: "classroom_b2_candidate" }]));
    const controller = new AbortController();
    const result = await getPresetCatalog(controller.signal, {
      baseUrl: "https://api.example.test/root/",
      fetchImpl: fetchImpl as unknown as typeof fetch,
    });
    expect(result).toEqual([{ preset_id: "classroom_b2_candidate" }]);
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("https://api.example.test/root/api/presets");
    expect(init).toEqual({ signal: controller.signal });
  });

  it("POST /api/compare/preset 只发送传入的精简请求对象", async () => {
    const request: PresetComparisonRequest = {
      preset_id: "classroom_b2_candidate",
      preset_version: "5.4A-1",
      years: 50,
      intervention_year: 15,
      policy: { intensity: 2 },
      output_level: "summary",
      cache: true,
    };
    const fetchImpl = vi.fn(async () => jsonResponse({ accepted: true }));
    const controller = new AbortController();
    await expect(postPresetComparison(request, controller.signal, {
      baseUrl: "https://api.example.test/",
      fetchImpl: fetchImpl as unknown as typeof fetch,
    })).resolves.toEqual({ accepted: true });
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("https://api.example.test/api/compare/preset");
    expect(init).toMatchObject({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
    });
    expect(JSON.parse(String(init.body))).toEqual(request);
  });

  it.each([
    [422, "validation"],
    [429, "busy"],
    [504, "timeout"],
  ] as const)("B2 POST 的 HTTP %i 继续沿用 %s 分类与字段错误", async (status, kind) => {
    const request = {} as PresetComparisonRequest;
    const fetchImpl = vi.fn(async () => jsonResponse({
      error: {
        code: "B2_ERROR",
        field: "policy.rates",
        message: "工程预设参数无效",
        details: { bracket: 2 },
      },
    }, status));
    await expect(postPresetComparison(request, new AbortController().signal, {
      fetchImpl: fetchImpl as unknown as typeof fetch,
    })).rejects.toMatchObject({
      kind,
      status,
      code: "B2_ERROR",
      field: "policy.rates",
      message: "工程预设参数无效",
      details: { bracket: 2 },
    });
  });
});
