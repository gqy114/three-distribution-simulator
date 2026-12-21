import { afterEach, describe, expect, it, vi } from "vitest";
import { CLASSROOM_DEFAULTS } from "../data";
import {
  B2_PRESET_ID,
  B2_PRESET_VERSION,
  B2PresetError,
  createB2Draft,
  readB2Preset,
} from "./b2Preset";
import {
  createProductionApi,
  createProductionLoader,
} from "./productionLoader";
import {
  createSimulationInput,
  DEFAULT_TAX_BRACKETS,
} from "./taxBrackets";
import type { SimulationRun } from "./simulationRun";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function catalogItem(overrides: Record<string, unknown> = {}) {
  return {
    preset_id: B2_PRESET_ID,
    preset_version: B2_PRESET_VERSION,
    display_name: "课堂 B2 候选（联调）",
    status: "candidate",
    teacher_confirmed: false,
    synthetic: true,
    sample_count: 3000,
    baseline: {
      rates: [0.05, 0.1, 0.2, 0.3, 0.35],
      thresholds: [36000, 144000, 300000, 420000],
      intensity: 1,
      medical_standard: 1500,
    },
    ...overrides,
  };
}

function b2Run(): SimulationRun {
  const preset = readB2Preset([catalogItem()]);
  const draft = createB2Draft(preset);
  draft.classroom = {
    ...draft.classroom,
    scenario: "donation",
    strength: 2,
  };
  return {
    mode: "b2_preset",
    input: createSimulationInput(draft.classroom, draft.taxBrackets),
    preset,
    medicalStandard: 1500,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("正式生产入口 loader", () => {
  it("把当前输入映射并 POST 到 /api/compare，失败时不会切换演示数据", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://backend.example.test/root/");
    const fetchImpl = vi.fn(async () => jsonResponse({ accepted: true }));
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

  it("B2 先读取并校验目录，再用同一基址 POST 精简工程预设请求", async () => {
    const fetchImpl = vi.fn(async (url: string) => url.endsWith("/api/presets")
      ? jsonResponse([catalogItem()])
      : jsonResponse({ accepted: true }));
    const api = createProductionApi({
      baseUrl: "https://backend.example.test/root/",
      fetchImpl: fetchImpl as unknown as typeof fetch,
    });
    const controller = new AbortController();
    await expect(api.loadSimulation(b2Run(), controller.signal)).resolves.toEqual({ accepted: true });

    expect(fetchImpl).toHaveBeenCalledTimes(2);
    const [catalogUrl, catalogInit] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(catalogUrl).toBe("https://backend.example.test/root/api/presets");
    expect(catalogInit).toEqual({ signal: controller.signal });
    const [compareUrl, compareInit] = fetchImpl.mock.calls[1] as unknown as [string, RequestInit];
    expect(compareUrl).toBe("https://backend.example.test/root/api/compare/preset");
    expect(compareInit).toMatchObject({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
    });
    expect(JSON.parse(String(compareInit.body))).toEqual({
      preset_id: B2_PRESET_ID,
      preset_version: B2_PRESET_VERSION,
      years: 50,
      intervention_year: 15,
      policy: { intensity: 2 },
      output_level: "summary",
      cache: true,
    });
  });

  it("目录版本或状态不符时在 POST 前停止并要求更新", async () => {
    const fetchImpl = vi.fn(async () => jsonResponse([
      catalogItem({ status: "test_only" }),
    ]));
    const api = createProductionApi({
      baseUrl: "https://backend.example.test/",
      fetchImpl: fetchImpl as unknown as typeof fetch,
    });
    await expect(api.loadSimulation(b2Run(), new AbortController().signal))
      .rejects.toMatchObject({ code: "preset_version_mismatch" });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("目录在请求之间变化时拒绝静默沿用旧版本或旧 baseline", async () => {
    const changedBaseline = {
      rates: [0.05, 0.1, 0.2, 0.3, 0.36],
      thresholds: [36000, 144000, 300000, 420000],
      intensity: 1,
      medical_standard: 1500,
    };
    const fetchImpl = vi.fn(async () => jsonResponse([
      catalogItem({ baseline: changedBaseline }),
    ]));
    const api = createProductionApi({ fetchImpl: fetchImpl as unknown as typeof fetch });
    const failure = await api.loadSimulation(b2Run(), new AbortController().signal).catch(error => error);
    expect(failure).toBeInstanceOf(B2PresetError);
    expect(failure).toMatchObject({ code: "preset_changed" });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });
});
