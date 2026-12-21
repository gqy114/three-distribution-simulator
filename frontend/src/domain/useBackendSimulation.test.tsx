// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CLASSROOM_DEFAULTS, demoWorldFrames } from "../data";
import type { ClassroomSettings } from "../data";
import { ComparisonApiError } from "./comparisonApi";
import {
  B2_PRESET_ID,
  B2_PRESET_VERSION,
  B2PresetError,
  createB2Draft,
  readB2Preset,
} from "./b2Preset";
import type { B2Preset } from "./b2Preset";
import type { B2PresetSimulationRun } from "./simulationRun";
import {
  createSimulationInput,
  DEFAULT_TAX_BRACKETS,
} from "./taxBrackets";
import type { SimulationInput } from "./taxBrackets";
import type { SimulationRun } from "./simulationRun";
import { useBackendSimulation } from "./useBackendSimulation";
import type {
  BackendSimulationLoader,
  SimulationLoader,
} from "./useBackendSimulation";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

function input(overrides: Partial<ClassroomSettings> = {}): SimulationInput {
  return createSimulationInput(
    { ...CLASSROOM_DEFAULTS, ...overrides },
    DEFAULT_TAX_BRACKETS,
  );
}

function payload(source: SimulationInput) {
  const frames = demoWorldFrames(source.classroom);
  return {
    units: { money: "wan-yuan", shares: "ratio", taxRates: "ratio", households: "household" },
    baseline: frames.baseline,
    intervention: frames.intervention,
  };
}

function deferredLoader() {
  const pending: Array<{
    input: SimulationInput;
    signal: AbortSignal;
    resolve: (value: unknown) => void;
    reject: (reason?: unknown) => void;
  }> = [];
  const loader = vi.fn<SimulationLoader>((requestInput, signal) =>
    new Promise((resolve, reject) => {
      pending.push({ input: requestInput, signal, resolve, reject });
    }));
  return { loader, pending };
}

function b2Preset(): B2Preset {
  return readB2Preset([{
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
  }]);
}

function b2Run(medicalStandard = 1500, preset: B2Preset = b2Preset()): B2PresetSimulationRun {
  const draft = createB2Draft(preset);
  return {
    mode: "b2_preset",
    input: createSimulationInput(draft.classroom, draft.taxBrackets),
    preset,
    medicalStandard,
  };
}

function deferredBackendLoader() {
  const pending: Array<{
    source: SimulationRun | SimulationInput;
    signal: AbortSignal;
    resolve: (value: unknown) => void;
    reject: (reason?: unknown) => void;
  }> = [];
  const loader = vi.fn<BackendSimulationLoader>((source, signal) => new Promise((resolve, reject) => {
    pending.push({ source, signal, resolve, reject });
  }));
  return { loader, pending };
}

async function flushPromises() {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
}

describe("useBackendSimulation 请求调度", () => {
  it("约 300ms 防抖，合并连续参数变化且只提交最后一次输入", async () => {
    vi.useFakeTimers();
    const { loader, pending } = deferredLoader();
    const first = input({ strength: 45 });
    const second = input({ strength: 60 });
    const { rerender } = renderHook(
      ({ source }) => useBackendSimulation(loader, source, { debounceMs: 300 }),
      { initialProps: { source: first } },
    );

    await act(async () => { vi.advanceTimersByTime(299); });
    expect(loader).not.toHaveBeenCalled();

    rerender({ source: second });
    await act(async () => { vi.advanceTimersByTime(299); });
    expect(loader).not.toHaveBeenCalled();

    await act(async () => { vi.advanceTimersByTime(1); });
    expect(loader).toHaveBeenCalledTimes(1);
    expect(pending[0].input).toBe(second);
    expect(pending[0].input.classroom.strength).toBe(60);
  });

  it("输入变化会取消旧请求，迟到的旧响应不能覆盖新结果", async () => {
    const { loader, pending } = deferredLoader();
    const first = input({ strength: 40 });
    const second = input({ strength: 70 });
    const { result, rerender } = renderHook(
      ({ source }) => useBackendSimulation(loader, source, { debounceMs: 0 }),
      { initialProps: { source: first } },
    );
    expect(loader).toHaveBeenCalledTimes(1);
    const firstSignal = pending[0].signal;

    rerender({ source: second });
    expect(loader).toHaveBeenCalledTimes(2);
    expect(firstSignal.aborted).toBe(true);
    expect(pending[1].signal.aborted).toBe(false);

    const expected = demoWorldFrames(second.classroom).intervention[20].groups[0].assets;
    await act(async () => {
      pending[1].resolve(payload(second));
      await flushPromises();
    });
    expect(result.current.phase).toBe("ready");
    expect(result.current.stale).toBe(false);
    expect(result.current.dataset?.frames?.intervention[20].groups[0].assets).toBe(expected);

    const oldValue = demoWorldFrames(first.classroom).intervention[20].groups[0].assets;
    expect(oldValue).not.toBe(expected);
    await act(async () => {
      pending[0].resolve(payload(first));
      await flushPromises();
    });
    expect(result.current.phase).toBe("ready");
    expect(result.current.dataset?.frames?.intervention[20].groups[0].assets).toBe(expected);
  });

  it("重新计算保留上次有效结果并标记 stale，失败后继续保留", async () => {
    const { loader, pending } = deferredLoader();
    const first = input({ strength: 40 });
    const second = input({ strength: 70 });
    const { result, rerender } = renderHook(
      ({ source }) => useBackendSimulation(loader, source, { debounceMs: 0 }),
      { initialProps: { source: first } },
    );
    await act(async () => {
      pending[0].resolve(payload(first));
      await flushPromises();
    });
    const firstDataset = result.current.dataset;
    expect(firstDataset).not.toBeNull();

    rerender({ source: second });
    expect(result.current.phase).toBe("loading");
    expect(result.current.dataset).toBe(firstDataset);
    expect(result.current.stale).toBe(true);

    const failure = new ComparisonApiError("validation", "字段 policy.rates：税率无效", {
      status: 422,
      code: "INVALID_TAX_RATE_ORDER",
      field: "policy.rates",
    });
    await act(async () => {
      pending[1].reject(failure);
      await flushPromises();
    });
    expect(result.current.phase).toBe("error");
    expect(result.current.dataset).toBe(firstDataset);
    expect(result.current.stale).toBe(true);
    expect(result.current.failure).toMatchObject({
      kind: "validation",
      status: 422,
      code: "INVALID_TAX_RATE_ORDER",
      field: "policy.rates",
    });
  });

  it("手动重试会立即发出当前输入的请求，不等待防抖", async () => {
    vi.useFakeTimers();
    let attempt = 0;
    const loader = vi.fn<SimulationLoader>(async (source) => {
      attempt += 1;
      if (attempt === 1) {
        throw new ComparisonApiError("busy", "后端正忙", { status: 429, code: "BUSY" });
      }
      return payload(source);
    });
    const source = input();
    const { result } = renderHook(
      () => useBackendSimulation(loader, source, { debounceMs: 300 }),
      { initialProps: {} },
    );
    expect(loader).not.toHaveBeenCalled();

    await act(async () => {
      vi.advanceTimersByTime(300);
      await flushPromises();
    });
    expect(result.current.phase).toBe("error");
    expect(result.current.failure?.kind).toBe("busy");
    expect(loader).toHaveBeenCalledTimes(1);

    await act(async () => {
      result.current.retry();
      await flushPromises();
    });
    expect(loader).toHaveBeenCalledTimes(2);
    expect(result.current.phase).toBe("ready");
    expect(result.current.stale).toBe(false);
  });

  it("首次计算未完成时切换 B2 会排队，不并发提交，旧请求结束后只提交 B2", async () => {
    const { loader, pending } = deferredBackendLoader();
    const local = input();
    const b2 = b2Run();
    const { result, rerender } = renderHook(
      ({ source }) => useBackendSimulation(loader, source, { debounceMs: 0 }),
      { initialProps: { source: local as SimulationRun | SimulationInput } },
    );
    expect(loader).toHaveBeenCalledTimes(1);

    rerender({ source: b2 });
    expect(loader).toHaveBeenCalledTimes(1);
    expect(result.current.phase).toBe("loading");
    expect(result.current.waitingForPrevious).toBe(true);
    expect(pending[0].signal.aborted).toBe(false);

    await act(async () => {
      pending[0].resolve(payload(local));
      await flushPromises();
    });
    expect(loader).toHaveBeenCalledTimes(2);
    expect(loader.mock.calls[1][0]).toBe(b2);
    expect(result.current.waitingForPrevious).toBe(false);

    await act(async () => {
      pending[1].resolve(payload(b2.input));
      await flushPromises();
    });
    expect(result.current.phase).toBe("ready");
    expect(result.current.dataset).not.toBeNull();
  });

  it("跨模式等待期间切回仍在计算的同一本地请求会直接复用，不重复提交", async () => {
    const { loader, pending } = deferredBackendLoader();
    const local = input();
    const { result, rerender } = renderHook(
      ({ source }) => useBackendSimulation(loader, source, { debounceMs: 0 }),
      { initialProps: { source: local as SimulationRun | SimulationInput } },
    );

    rerender({ source: b2Run() });
    expect(result.current.waitingForPrevious).toBe(true);
    rerender({ source: local });
    expect(result.current.waitingForPrevious).toBe(false);
    expect(loader).toHaveBeenCalledTimes(1);
    expect(pending[0].signal.aborted).toBe(false);

    await act(async () => {
      pending[0].resolve(payload(local));
      await flushPromises();
    });
    expect(loader).toHaveBeenCalledTimes(1);
    expect(result.current.phase).toBe("ready");
  });

  it("跨模式等待期间连续修改 B2 参数时只提交最后一次目标", async () => {
    const { loader, pending } = deferredBackendLoader();
    const local = input();
    const first = b2Run();
    const changedMedical = b2Run(3000);
    const { rerender } = renderHook(
      ({ source }) => useBackendSimulation(loader, source, { debounceMs: 0 }),
      { initialProps: { source: local as SimulationRun | SimulationInput } },
    );

    rerender({ source: first });
    rerender({ source: changedMedical });
    expect(loader).toHaveBeenCalledTimes(1);

    await act(async () => {
      pending[0].resolve(payload(local));
      await flushPromises();
    });
    expect(loader).toHaveBeenCalledTimes(2);
    expect(loader.mock.calls[1][0]).toBe(changedMedical);
  });

  it("同一 B2 模式的覆盖项和预设版本变化会取消旧请求并产生新请求", async () => {
    const { loader, pending } = deferredBackendLoader();
    const first = b2Run();
    const changedMedical = b2Run(3000);
    const changedVersion: SimulationRun = {
      ...first,
      preset: { ...first.preset, presetVersion: "5.4A-2" },
    };
    const { rerender } = renderHook(
      ({ source }) => useBackendSimulation(loader, source, { debounceMs: 0 }),
      { initialProps: { source: first as SimulationRun | SimulationInput } },
    );
    expect(loader).toHaveBeenCalledTimes(1);

    rerender({ source: changedMedical });
    expect(loader).toHaveBeenCalledTimes(2);
    expect(pending[0].signal.aborted).toBe(true);
    expect(loader.mock.calls[1][0]).toBe(changedMedical);

    rerender({ source: changedVersion });
    expect(loader).toHaveBeenCalledTimes(3);
    expect(pending[1].signal.aborted).toBe(true);
    expect(loader.mock.calls[2][0]).toMatchObject({
      mode: "b2_preset",
      preset: { presetVersion: "5.4A-2" },
      medicalStandard: 1500,
    });
  });

  it("B2 目录版本错误转为响应契约失败并保留重试入口，不静默回退", async () => {
    vi.useFakeTimers();
    const validPayload = payload(b2Run().input);
    let attempt = 0;
    const loader = vi.fn<BackendSimulationLoader>(async () => {
      attempt += 1;
      if (attempt === 1) {
        throw new B2PresetError(
          "preset_version_mismatch",
          "B2 预设版本不符合要求，请更新后重新选择工程模式。",
        );
      }
      return validPayload;
    });
    const source = b2Run();
    const { result } = renderHook(
      () => useBackendSimulation(loader, source, { debounceMs: 300 }),
      { initialProps: {} },
    );
    await act(async () => {
      vi.advanceTimersByTime(300);
      await flushPromises();
    });
    expect(result.current.phase).toBe("error");
    expect(result.current.failure).toMatchObject({
      kind: "invalid-response",
      code: "preset_version_mismatch",
    });
    expect(result.current.dataset).toBeNull();

    await act(async () => {
      result.current.retry();
      await flushPromises();
    });
    expect(loader).toHaveBeenCalledTimes(2);
    expect(result.current.phase).toBe("ready");
  });
});
