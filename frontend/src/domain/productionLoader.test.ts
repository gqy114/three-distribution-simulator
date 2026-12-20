import { afterEach, describe, expect, it, vi } from "vitest";
import { CLASSROOM_DEFAULTS } from "../data";
import { createProductionLoader } from "./productionLoader";
import {
  createSimulationInput,
  DEFAULT_TAX_BRACKETS,
} from "./taxBrackets";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("正式生产入口 loader", () => {
  it("把当前输入映射并 POST 到 /api/compare，失败时不会切换演示数据", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://backend.example.test/root/");
    const fetchImpl = vi.fn(async () => new Response(JSON.stringify({ accepted: true }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchImpl);
    const load = createProductionLoader();
    const input = createSimulationInput(CLASSROOM_DEFAULTS, DEFAULT_TAX_BRACKETS);

    const result = await load(input, new AbortController().signal);

    expect(result).toEqual({ accepted: true });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("https://backend.example.test/root/api/compare");
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({ "Content-Type": "application/json" });
    const body = JSON.parse(String(init.body));
    expect(body.output_level).toBe("summary");
    expect(body.households).toHaveLength(3000);
    expect(body.policy.intensity).toBe(CLASSROOM_DEFAULTS.strength);
  });
});
