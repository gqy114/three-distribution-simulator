// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CLASSROOM_DEFAULTS, demoWorldFrames } from "../data";
import type { ClassroomSettings } from "../data";
import { ComparisonApiError } from "./comparisonApi";
import {
  createSimulationInput,
  DEFAULT_TAX_BRACKETS,
} from "./taxBrackets";
import type { SimulationInput } from "./taxBrackets";
import { useBackendSimulation } from "./useBackendSimulation";
import type { SimulationLoader } from "./useBackendSimulation";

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
});
