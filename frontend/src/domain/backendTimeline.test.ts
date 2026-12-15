import { describe, expect, it, vi } from "vitest";
import { CLASSROOM_DEFAULTS, demoWorldFrames } from "../data";
import type { WorldFrames, YearFrame } from "../data";
import { adaptBackendTimeline } from "./backendTimeline";
import { FRONTEND_FALLBACK_PARAMETER_CAPABILITIES } from "./parameterCapabilities";

const units = { money: "wan-yuan", shares: "ratio", taxRates: "ratio", households: "household" } as const;

function payload(frames: WorldFrames, capabilities?: readonly string[]) {
  return {
    units,
    baseline: frames.baseline,
    intervention: frames.intervention,
    ...(capabilities ? { capabilities: { supportedParameters: capabilities } } : {}),
  };
}

function addConduction(frame: YearFrame, values: Partial<YearFrame["groups"][number]>, groupIndex = 0): YearFrame {
  return {
    ...frame,
    groups: frame.groups.map((group, index) => index === groupIndex ? { ...group, ...values } : group),
  };
}

describe("后端年度汇总适配与传导字段", () => {
  const frames = demoWorldFrames(CLASSROOM_DEFAULTS);

  it("接受 51 个快照和缺失的传导字段，缺失保持 undefined 而不补零", () => {
    const result = adaptBackendTimeline(payload(frames), 15, () => frames, true);
    expect(result.source).toBe("backend");
    expect(result.parameterCapabilities).toEqual(FRONTEND_FALLBACK_PARAMETER_CAPABILITIES);
    expect(result.frames).not.toBeNull();
    if (!result.frames) throw new Error("后端适配结果不应为空");
    expect(result.frames.intervention[20].groups[0].taxPaid).toBeUndefined();
  });

  it("保留部分和完整的传导字段，null 按缺失读取", () => {
    const intervention = frames.intervention.map((frame, year) => year === 20
      ? addConduction(frame, { taxPaid: 12, socialSecurityFund: null, savings: 30, propertyIncome: 4 })
      : frame);
    const result = adaptBackendTimeline(payload({ ...frames, intervention }), 15, () => frames, true);
    if (!result.frames) throw new Error("后端适配结果不应为空");
    const group = result.frames.intervention[20].groups[0];
    expect(group.taxPaid).toBe(12);
    expect(group.socialSecurityFund).toBeNull();
    expect(group.savings).toBe(30);
    expect(group.propertyIncome).toBe(4);
  });

  it("接受后端能力声明，并自动确定参数接入来源", () => {
    const result = adaptBackendTimeline(payload(frames, ["scenario", "tax0", "tax0Limit", "tax0"]), 15, () => frames, true);
    expect(result.parameterCapabilities).toEqual({
      source: "backend",
      supportedParameters: ["scenario", "tax0", "tax0Limit"],
    });
  });

  it("拒绝短序列、初值分叉、实施时仍分叉及传导字段提前变化", () => {
    const fallback = vi.fn(() => frames);
    expect(() => adaptBackendTimeline({ ...payload(frames), intervention: frames.intervention.slice(1) }, 15, fallback, true))
      .toThrow("51 个快照");

    const initial = frames.intervention.map((frame, year) => year === 0
      ? addConduction(frame, { taxPaid: 1 })
      : frame);
    expect(() => adaptBackendTimeline(payload({ ...frames, intervention: initial }), 15, fallback, true))
      .toThrow("第 0 年快照");

    const atReferenceYear = frames.intervention.map((frame, year) => year === 15
      ? addConduction(frame, { savings: 2 })
      : frame);
    expect(() => adaptBackendTimeline(payload({ ...frames, intervention: atReferenceYear }), 15, fallback, true))
      .toThrow("第 15 年");
  });

  it("拒绝单位缺失或错误、字段类型错误和能力声明格式错误", () => {
    const fallback = vi.fn(() => frames);
    expect(() => adaptBackendTimeline({ baseline: frames.baseline, intervention: frames.intervention }, 15, fallback, true))
      .toThrow("缺少 units");
    expect(() => adaptBackendTimeline({ ...payload(frames), units: { ...units, money: "yuan" } }, 15, fallback, true))
      .toThrow("金额单位");
    expect(() => adaptBackendTimeline({ ...payload(frames), units: { ...units, shares: "percent" } }, 15, fallback, true))
      .toThrow("占比单位");
    expect(() => adaptBackendTimeline({ ...payload(frames), units: { ...units, taxRates: "percent" } }, 15, fallback, true))
      .toThrow("税率单位");
    expect(() => adaptBackendTimeline({ ...payload(frames), units: { ...units, households: "person" } }, 15, fallback, true))
      .toThrow("户数单位");

    const malformed = frames.intervention.map((frame, year) => year === 20
      ? { ...frame, groups: frame.groups.map((group, index) => index === 0 ? { ...group, taxPaid: "12" } : group) }
      : frame);
    expect(() => adaptBackendTimeline({ ...payload(frames), intervention: malformed }, 15, fallback, true))
      .toThrow("taxPaid 只能是有限数值或 null");
    expect(() => adaptBackendTimeline({
      ...payload(frames),
      capabilities: { supportedParameters: [1] },
    }, 15, fallback, true)).toThrow("只能包含非空字符串");
  });

  it("生产环境校验失败时不回退演示数据", () => {
    const fallback = vi.fn(() => frames);
    expect(() => adaptBackendTimeline(null, 15, fallback, false))
      .toThrow("仿真序列校验失败");
    expect(fallback).not.toHaveBeenCalled();
  });
});
