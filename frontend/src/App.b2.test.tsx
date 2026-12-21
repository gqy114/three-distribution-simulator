// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { demoWorldFrames } from "./data";
import {
  B2_PRESET_ID,
  B2_PRESET_VERSION,
} from "./domain/b2Preset";
import { ComparisonApiError } from "./domain/comparisonApi";
import type { PresetCatalogLoader } from "./domain/comparisonApi";
import { normalizeSimulationRun } from "./domain/simulationRun";
import type {
  BackendSimulationLoader,
  SimulationSource,
} from "./domain/useBackendSimulation";

vi.mock("./TrendChart", () => ({ TrendChart: () => null }));
vi.mock("./DistributionCharts", () => ({ WealthChart: () => null, HouseholdChart: () => null }));
vi.mock("./PolicyComparison", () => ({ PolicyComparison: () => null }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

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

function backendPayload(source: SimulationSource) {
  const input = normalizeSimulationRun(source).input;
  const worlds = demoWorldFrames(input.classroom);
  return {
    units: {
      money: "wan-yuan",
      shares: "ratio",
      taxRates: "ratio",
      households: "household",
    },
    baseline: worlds.baseline,
    intervention: worlds.intervention,
  };
}

function dataModeButton(container: HTMLElement) {
  const button = container.querySelector('button[data-data-mode="b2_preset"]');
  if (!(button instanceof HTMLButtonElement)) throw new Error("找不到 B2 工程预设按钮");
  return button;
}

function deferredBackendLoader() {
  const pending: Array<{
    source: SimulationSource;
    resolve: (value: unknown) => void;
    reject: (reason?: unknown) => void;
  }> = [];
  const loader = vi.fn<BackendSimulationLoader>((source, _signal) =>
    new Promise((resolve, reject) => {
      pending.push({ source, resolve, reject });
    }));
  return { loader, pending };
}

describe("App 中的 B2 工程预设接入", () => {
  it("默认仍加载本地完整模式；主动选择后才读取目录并切换精简 B2 请求", async () => {
    const loadSimulation = vi.fn<BackendSimulationLoader>(async source => backendPayload(source));
    const loadPresetCatalog = vi.fn<PresetCatalogLoader>(async () => [catalogItem()]);
    const { container } = render(
      <App
        loadSimulation={loadSimulation}
        loadPresetCatalog={loadPresetCatalog}
      />,
    );

    await waitFor(() => expect(screen.getByText("实验观察")).toBeTruthy(), { timeout: 3000 });
    expect(dataModeButton(container).getAttribute("aria-pressed")).toBe("false");
    expect(loadPresetCatalog).not.toHaveBeenCalled();
    expect(loadSimulation).toHaveBeenCalledTimes(1);
    expect(normalizeSimulationRun(loadSimulation.mock.calls[0][0]).mode).toBe("local_full");

    fireEvent.click(dataModeButton(container));
    await waitFor(() => expect(loadPresetCatalog).toHaveBeenCalledTimes(1));
    const catalogSignal = loadPresetCatalog.mock.calls[0][0];
    expect(catalogSignal).toBeInstanceOf(AbortSignal);

    await waitFor(() => expect(loadSimulation).toHaveBeenCalledTimes(2), { timeout: 3000 });
    const b2Run = normalizeSimulationRun(loadSimulation.mock.calls[1][0]);
    expect(b2Run.mode).toBe("b2_preset");
    if (b2Run.mode !== "b2_preset") throw new Error("未切换到 B2 运行模式");
    expect(b2Run.preset.presetVersion).toBe(B2_PRESET_VERSION);
    expect(b2Run.input.classroom).toMatchObject({
      scenario: "baseline",
      strength: 1,
      amount: 0,
      intervention: 15,
    });
    expect(b2Run.medicalStandard).toBe(1500);

    await waitFor(() => {
      expect(dataModeButton(container).getAttribute("aria-pressed")).toBe("true");
      expect(container.querySelector("#amount")).toBeNull();
      expect(screen.getAllByText(/捐前劳动税基 5%/).length).toBeGreaterThan(0);
    }, { timeout: 3000 });
    expect(loadPresetCatalog).toHaveBeenCalledTimes(1);
    const workspaceHead = container.querySelector(".workspace-head");
    expect(workspaceHead?.querySelector('button[data-data-mode="b2_preset"]')).toBeTruthy();
    expect(workspaceHead?.querySelector(".classroom-context")).toBeTruthy();
  });

  it("区分基准参数和未生效年份，重复点选方案保留调整与观察年份", async () => {
    const loadSimulation = vi.fn<BackendSimulationLoader>(async source => backendPayload(source));
    const loadPresetCatalog = vi.fn<PresetCatalogLoader>(async () => [catalogItem()]);
    const { container } = render(<App loadSimulation={loadSimulation} loadPresetCatalog={loadPresetCatalog} />);
    await screen.findByText("实验观察");
    fireEvent.click(dataModeButton(container));
    await waitFor(() => expect(container.querySelector("#strength:disabled")).toBeTruthy());
    fireEvent.click(container.querySelector('[data-scenario="donation"]')!);
    await screen.findByText(/政策参数与基准相同。请调节捐赠强度/);
    fireEvent.change(container.querySelector("#year")!, { target: { value: "15" } });
    fireEvent.change(container.querySelector("#strength")!, { target: { value: "2" } });
    const jump = await screen.findByRole("button", { name: "查看第 16 年" });
    expect(screen.getByText(/调整尚未生效/)).toBeTruthy();
    fireEvent.click(jump);
    const calls = loadSimulation.mock.calls.length;
    fireEvent.click(dataModeButton(container));
    expect(loadPresetCatalog).toHaveBeenCalledTimes(1);
    expect(loadSimulation).toHaveBeenCalledTimes(calls);
    expect(container.querySelector<HTMLInputElement>("#strength")?.value).toBe("2");
    expect(container.querySelector<HTMLInputElement>("#year")?.value).toBe("16");
    expect(container.querySelector(".policy-summary")?.textContent).toContain("本年家庭");
  });

  it("首次计算未完成时切换 B2 显示等待状态，旧请求结束后才提交 B2", async () => {
    const { loader, pending } = deferredBackendLoader();
    const loadPresetCatalog = vi.fn<PresetCatalogLoader>(async () => [catalogItem()]);
    const { container } = render(
      <App loadSimulation={loader} loadPresetCatalog={loadPresetCatalog} />,
    );

    await waitFor(() => expect(loader).toHaveBeenCalledTimes(1), { timeout: 3000 });
    expect(normalizeSimulationRun(pending[0].source).mode).toBe("local_full");
    fireEvent.click(dataModeButton(container));

    expect(await screen.findByRole("heading", { name: "等待前一次计算结束" })).toBeTruthy();
    expect(screen.getByText(/当前计算结束后只会提交最后一次选择/)).toBeTruthy();
    expect(loader).toHaveBeenCalledTimes(1);
    expect(pending[0].source).toBeTruthy();

    pending[0].resolve(backendPayload(pending[0].source));
    await waitFor(() => expect(loader).toHaveBeenCalledTimes(2), { timeout: 3000 });
    expect(normalizeSimulationRun(pending[1].source).mode).toBe("b2_preset");
  });

  it("B2 首次请求返回 429 时显示繁忙提示和可见重试，不自动循环提交", async () => {
    const loadSimulation = vi.fn<BackendSimulationLoader>()
      .mockImplementationOnce(async source => backendPayload(source))
      .mockRejectedValueOnce(new ComparisonApiError(
        "busy",
        "后端正忙，请稍后重试",
        { status: 429, code: "BUSY" },
      ))
      .mockImplementationOnce(async source => backendPayload(source));
    const loadPresetCatalog = vi.fn<PresetCatalogLoader>(async () => [catalogItem()]);
    const { container } = render(
      <App loadSimulation={loadSimulation} loadPresetCatalog={loadPresetCatalog} />,
    );

    await waitFor(() => expect(screen.getByText("实验观察")).toBeTruthy(), { timeout: 3000 });
    fireEvent.click(dataModeButton(container));
    expect(await screen.findByText("后端计算失败", {}, { timeout: 3000 })).toBeTruthy();
    expect(screen.getByText(/后端计算名额暂时已满/)).toBeTruthy();
    expect(loadSimulation).toHaveBeenCalledTimes(2);

    fireEvent.click(screen.getByRole("button", { name: "重试当前参数" }));
    await waitFor(() => expect(loadSimulation).toHaveBeenCalledTimes(3), { timeout: 3000 });
    await waitFor(() => expect(screen.getByText("实验观察")).toBeTruthy(), { timeout: 3000 });
    expect(dataModeButton(container).getAttribute("aria-pressed")).toBe("true");
  });

  it("目录版本错误时提示更新、保持本地模式和用户重新选择的入口", async () => {
    const loadSimulation = vi.fn<BackendSimulationLoader>(async source => backendPayload(source));
    const loadPresetCatalog = vi.fn<PresetCatalogLoader>(async () => [
      catalogItem({ preset_version: "5.4A-0" }),
    ]);
    const { container } = render(
      <App
        loadSimulation={loadSimulation}
        loadPresetCatalog={loadPresetCatalog}
      />,
    );

    await waitFor(() => expect(screen.getByText("实验观察")).toBeTruthy(), { timeout: 3000 });
    fireEvent.click(dataModeButton(container));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("请更新");
    expect(screen.getByRole("button", { name: "重新读取课堂方案" })).toBeTruthy();
    expect(dataModeButton(container).getAttribute("aria-pressed")).toBe("false");
    expect(loadSimulation).toHaveBeenCalledTimes(1);
    expect(loadPresetCatalog).toHaveBeenCalledTimes(1);
  });
});
