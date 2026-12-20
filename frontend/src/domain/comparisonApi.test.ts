import { describe, expect, it, vi } from "vitest";
import type { ComparisonRequest } from "./comparisonRequest";
import {
  ComparisonApiError,
  postComparison,
  readApiError,
} from "./comparisonApi";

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
