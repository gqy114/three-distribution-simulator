import { describe, expect, it } from "vitest";
import { CLASSROOM_DEFAULTS } from "../data";
import type { ClassroomSettings } from "../data";
import {
  buildComparisonRequest,
  localPolicyChanges,
  FORBIDDEN_UI_ALIASES,
} from "./comparisonRequest";
import {
  createSimulationInput,
  DEFAULT_TAX_BRACKETS,
} from "./taxBrackets";
import type { TaxBracket } from "./taxBrackets";

function input(
  classroom: Partial<ClassroomSettings> = {},
  taxBrackets: readonly TaxBracket[] = DEFAULT_TAX_BRACKETS,
) {
  return createSimulationInput({ ...CLASSROOM_DEFAULTS, ...classroom }, taxBrackets);
}

const completeBrackets: readonly TaxBracket[] = [
  { upTo: 4, rate: 0.06 },
  { upTo: 12, rate: 0.12 },
  { upTo: 24, rate: 0.24 },
  { upTo: 36, rate: 0.34 },
  { upTo: null, rate: 0.39 },
];

describe("UI 输入映射为 POST /api/compare 请求", () => {
  it("共用金额及相同税率不计作差异，保留关闭捐赠和真实税率调整", () => {
    expect(localPolicyChanges(input({ amount: 8000 }))).toEqual({});
    expect(localPolicyChanges(input({ strength: 0 }))).toEqual({ intensity: 0 });
    expect(localPolicyChanges(input({ scenario: "redistribution", strength: 2 }, completeBrackets)))
      .toEqual({ rates: [0.06, 0.12, 0.24, 0.34, 0.39], thresholds: [40000, 120000, 240000, 360000] });
  });
  it("使用正式字段名、正确单位和默认课堂负载，不发送 UI 别名", () => {
    const request = buildComparisonRequest(input({ scenario: "donation" }, completeBrackets));

    expect(request).toMatchObject({
      years: 50,
      seed: 42,
      intervention_year: 15,
      output_level: "summary",
      cache: true,
      mode: "ordinary",
    });
    expect(request.households).toHaveLength(3000);
    expect(request.policy.rates).toEqual([0.06, 0.12, 0.24, 0.34, 0.39]);
    expect(request.policy.thresholds).toEqual([40000, 120000, 240000, 360000]);
    expect(request.policy.intensity).toBe(CLASSROOM_DEFAULTS.strength);
    expect(request.baseline.rates).toEqual([0.05, 0.1, 0.2, 0.3, 0.35]);
    expect(request.baseline.thresholds).toEqual([36000, 144000, 300000, 420000]);
    expect(request.baseline.donation_yuan).toBe(5000);
    expect("candidate" in request.baseline).toBe(false);

    const serialized = JSON.stringify(request);
    for (const alias of FORBIDDEN_UI_ALIASES) {
      expect(serialized).not.toContain('"' + alias + '"');
    }
    expect(serialized).not.toContain("recommendedValue");
  });

  it("未把万元门槛再乘一次，也未把税率百分数再除一次", () => {
    const request = buildComparisonRequest(input({ scenario: "redistribution" }, completeBrackets));

    expect(request.policy.rates?.[0]).toBe(0.06);
    expect(request.policy.thresholds?.[0]).toBe(40000);
    expect(request.baseline.thresholds[3]).toBe(420000);
  });

  it("门槛未完整填写时不提交 policy.thresholds，由后端沿用基准门槛", () => {
    const partial: readonly TaxBracket[] = [
      { upTo: 4, rate: 0.06 },
      { upTo: 12, rate: 0.12 },
      { upTo: undefined, rate: 0.24 },
      { upTo: undefined, rate: 0.34 },
      { upTo: null, rate: 0.39 },
    ];
    const request = buildComparisonRequest(input({ scenario: "redistribution" }, partial));
    expect(request.policy.thresholds).toBeUndefined();
    expect(request.policy.rates).toEqual([0.06, 0.12, 0.24, 0.34, 0.39]);
  });

  it("门槛尚未填齐但已填项非法时拒绝，不能静默丢弃用户输入", () => {
    const invalidPartial: readonly TaxBracket[] = [
      { upTo: 4, rate: 0.06 },
      { upTo: 0, rate: 0.12 },
      { upTo: undefined, rate: 0.24 },
      { upTo: undefined, rate: 0.34 },
      { upTo: null, rate: 0.39 },
    ];
    expect(() => buildComparisonRequest(input({ scenario: "redistribution" }, invalidPartial)))
      .toThrow("大于 0");
  });

  it("基准、再分配和叠加捐赠只提交对应的政策差异字段", () => {
    const baseline = buildComparisonRequest(input({ scenario: "baseline" }, completeBrackets));
    expect(baseline.policy).toEqual({});
    expect(baseline.baseline.donation_yuan).toBe(CLASSROOM_DEFAULTS.amount);

    const redistribution = buildComparisonRequest(input({ scenario: "redistribution" }, completeBrackets));
    expect(Object.keys(redistribution.policy).sort()).toEqual(["rates", "thresholds"]);
    expect("intensity" in redistribution.policy).toBe(false);

    const donation = buildComparisonRequest(input({ scenario: "donation" }, completeBrackets));
    expect(Object.keys(donation.policy).sort()).toEqual(["intensity", "rates", "thresholds"]);
    expect("donation_yuan" in donation.policy).toBe(false);
  });

  it("课堂 0～2 倍强度原值映射为后端 intensity，1 倍为基准", () => {
    const low = buildComparisonRequest(input({ scenario: "donation", strength: 0 }, completeBrackets));
    const baseline = buildComparisonRequest(input({ scenario: "donation", strength: 1 }, completeBrackets));
    const high = buildComparisonRequest(input({ scenario: "donation", strength: 2 }, completeBrackets));
    expect(low.policy.intensity).toBe(0);
    expect(baseline.policy.intensity).toBe(1);
    expect(high.policy.intensity).toBe(2);
  });

  it("实施年份按契约原值透传，不重复加减一年", () => {
    expect(buildComparisonRequest(input({ intervention: 15 })).intervention_year).toBe(15);
    expect(buildComparisonRequest(input({ intervention: 0 })).intervention_year).toBe(0);
    expect(buildComparisonRequest(input({ intervention: 50 })).intervention_year).toBe(50);
  });

  it("保持五档税率严格递增与完整门槛严格递增校验", () => {
    const rateOrder: readonly TaxBracket[] = [
      { upTo: undefined, rate: 0.06 },
      { upTo: undefined, rate: 0.05 },
      { upTo: undefined, rate: 0.2 },
      { upTo: undefined, rate: 0.3 },
      { upTo: null, rate: 0.35 },
    ];
    expect(() => buildComparisonRequest(input({}, rateOrder))).toThrow("第 2 档税率必须高于第 1 档税率");

    const thresholdOrder: readonly TaxBracket[] = [
      { upTo: 5, rate: 0.05 },
      { upTo: 4, rate: 0.1 },
      { upTo: 20, rate: 0.2 },
      { upTo: 30, rate: 0.3 },
      { upTo: null, rate: 0.35 },
    ];
    expect(() => buildComparisonRequest(input({}, thresholdOrder))).toThrow("第 2 档上限须高于第 1 档");
  });

  it("拒绝非法年份、负捐赠额和负力度", () => {
    expect(() => buildComparisonRequest(input({ intervention: 15.5 }))).toThrow("整数");
    expect(() => buildComparisonRequest(input({ intervention: 51 }))).toThrow("0 至 50");
    expect(() => buildComparisonRequest(input({ amount: -1 }))).toThrow("非负");
    expect(() => buildComparisonRequest(input({ strength: -1 }))).toThrow("非负");
    expect(() => buildComparisonRequest(input({ strength: 2.1 }))).toThrow("0 至 2 倍");
  });

  it("可按导出场景显式选择 full，但默认课堂请求仍为 summary", () => {
    expect(buildComparisonRequest(input(), { outputLevel: "full", cache: false })).toMatchObject({
      output_level: "full",
      cache: false,
    });
  });
});
