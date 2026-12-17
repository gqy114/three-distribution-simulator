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
      .toThrow("taxPaid 只能是后端指标对象、有限数值或 null");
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

function addRawFields(frame: YearFrame, values: Record<string, unknown>, groupIndex = 0): YearFrame {
  return {
    ...frame,
    groups: frame.groups.map((group, index) => index === groupIndex
      ? ({ ...group, ...values } as unknown as YearFrame["groups"][number])
      : group),
  };
}

describe("后端 Metric 对象、财富口径与人口字段", () => {
  const frames = demoWorldFrames(CLASSROOM_DEFAULTS);
  const metric = (value: number | null, unit = "CNY/year", available = true, reason: string | null = null) => (
    { value, unit, available, reason }
  );

  it("读取传导字段的 Metric 对象并保留完整单位信息", () => {
    const intervention = frames.intervention.map((frame, year) => year === 20
      ? addRawFields(frame, {
          taxPaid: metric(12),
          savings: metric(30, "CNY"),
          effectiveTaxRate: metric(0.2, "ratio"),
          socialSecurityFund: metric(null, "CNY/year", false, "测试不可用"),
        })
      : frame);
    const result = adaptBackendTimeline(payload({ ...frames, intervention }), 15, () => frames, true);
    if (!result.frames) throw new Error("后端适配结果不应为空");
    const group = result.frames.intervention[20].groups[0];
    expect(group.taxPaid).toBe(12 / 10000);
    expect(group.savings).toBe(30 / 10000);
    expect(group.effectiveTaxRate).toBe(0.2);
    expect(group.socialSecurityFund).toBeNull();
    expect(group.socialSecurityFund).not.toBe(0);
    expect(group.metrics?.taxPaid).toEqual(metric(12));
    expect(group.metrics?.socialSecurityFund).toEqual(metric(null, "CNY/year", false, "测试不可用"));
  });

  it("拒绝形态不完整的 Metric 对象", () => {
    const fallback = vi.fn(() => frames);
    const cases: Array<[string, Record<string, unknown>]> = [
      ["缺少 available", { taxPaid: { value: 1, unit: "CNY/year", reason: null } }],
      ["缺少 unit", { taxPaid: { value: 1, available: true, reason: null } }],
      ["可用但值为 null", { taxPaid: { value: null, unit: "CNY/year", available: true, reason: null } }],
      ["不可用却带值", { taxPaid: { value: 1, unit: "CNY/year", available: false, reason: "x" } }],
      ["可用值非有限", { taxPaid: { value: Number.NaN, unit: "CNY/year", available: true, reason: null } }],
      ["金额单位错误", { savings: { value: 1, unit: "CNY/year", available: true, reason: null } }],
    ];
    for (const [label, fields] of cases) {
      const intervention = frames.intervention.map((frame, year) => year === 20
        ? addRawFields(frame, fields)
        : frame);
      const field = "savings" in fields ? "savings" : "taxPaid";
      expect(() => adaptBackendTimeline(payload({ ...frames, intervention }), 15, fallback, true))
        .toThrow(field);
      expect(label.length).toBeGreaterThan(0);
    }
  });

  it("读取财富口径声明与净财富字段，拒绝未声明口径", () => {
    const intervention = frames.intervention.map((frame, year) => year === 20
      ? {
          ...frame,
          wealthBasis: "net_wealth" as const,
          totalNetWealthWan: 999.5,
          groups: frame.groups.map((group, index) => ({
            ...group,
            assetsBasis: "gross_assets",
            netWealthWan: index === 0 ? 123.4 : group.assets * .8,
          })),
        }
      : frame);
    const result = adaptBackendTimeline(payload({ ...frames, intervention }), 15, () => frames, true);
    if (!result.frames) throw new Error("后端适配结果不应为空");
    const frame = result.frames.intervention[20];
    expect(frame.wealthBasis).toBe("net_wealth");
    expect(frame.totalNetWealthWan).toBe(999.5);
    expect(frame.groups[0].netWealthWan).toBe(123.4);

    const wrongBasis = frames.intervention.map((item, year) => year === 20
      ? { ...item, wealthBasis: "gross_assets" as const }
      : item);
    expect(() => adaptBackendTimeline(payload({ ...frames, intervention: wrongBasis }), 15, () => frames, true))
      .toThrow("财富口径只支持 net_wealth");
    const wrongAssets = frames.intervention.map((item, year) => year === 20
      ? addRawFields(item, { assetsBasis: "net_wealth" })
      : item);
    expect(() => adaptBackendTimeline(payload({ ...frames, intervention: wrongAssets }), 15, () => frames, true))
      .toThrow("assetsBasis 只支持 gross_assets");

    const missingNetWealth = intervention.map((item, year) => {
      if (year !== 20) return item;
      const { netWealthWan: _netWealthWan, ...group } = item.groups[0];
      return {
        ...item,
        groups: [group, ...item.groups.slice(1)],
      };
    });
    expect(() => adaptBackendTimeline(payload({ ...frames, intervention: missingNetWealth }), 15, () => frames, true))
      .toThrow("netWealthWan");
  });

  it("财富占比不可用时拒绝且不以 0 代替", () => {
    const fallback = vi.fn(() => frames);
    const unavailable = frames.intervention.map((item, year) => year === 20
      ? addRawFields(item, { wealthShare: null })
      : item);
    expect(() => adaptBackendTimeline(payload({ ...frames, intervention: unavailable }), 15, fallback, true))
      .toThrow("净财富占比不可用");
    expect(fallback).not.toHaveBeenCalled();
  });

  it("人口字段透传可用值与显式不可用状态，不用户数替代", () => {
    const available = frames.intervention.map((frame, year) => year === 20
      ? addRawFields(frame, {
          population: 456, populationShare: 0.25,
          populationAvailable: true, populationShareAvailable: true,
        })
      : frame);
    const first = adaptBackendTimeline(payload({ ...frames, intervention: available }), 15, () => frames, true);
    if (!first.frames) throw new Error("后端适配结果不应为空");
    const filled = first.frames.intervention[20].groups[0];
    expect(filled.population).toBe(456);
    expect(filled.populationShare).toBe(0.25);
    expect(filled.populationAvailable).toBe(true);
    expect(filled.populationShareAvailable).toBe(true);

    const missing = frames.intervention.map((frame, year) => year === 20
      ? addRawFields(frame, {
          population: null, populationShare: null,
          populationAvailable: false, populationShareAvailable: false,
        })
      : frame);
    const second = adaptBackendTimeline(payload({ ...frames, intervention: missing }), 15, () => frames, true);
    if (!second.frames) throw new Error("后端适配结果不应为空");
    const empty = second.frames.intervention[20].groups[0];
    expect(empty.population).toBeNull();
    expect(empty.populationShare).toBeNull();
    expect(empty.populationShareAvailable).toBe(false);
    expect(empty.households).toBe(frames.intervention[20].groups[0].households);
  });
});
