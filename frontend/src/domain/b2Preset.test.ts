import { describe, expect, it } from "vitest";
import type { ClassroomSettings } from "../data";
import {
  B2_PRESET_ID,
  B2_PRESET_VERSION,
  B2PresetError,
  buildPresetComparisonRequest,
  createB2Draft,
  readB2Preset,
  sameB2Baseline,
} from "./b2Preset";
import type { B2Preset, B2PresetBaseline } from "./b2Preset";
import {
  cloneTaxBrackets,
  createSimulationInput,
  WAN_YUAN_TO_YUAN,
} from "./taxBrackets";
import type { TaxBracket } from "./taxBrackets";

const baseline: B2PresetBaseline = {
  rates: [0.05, 0.1, 0.2, 0.3, 0.35],
  thresholds: [36000, 144000, 300000, 420000],
  intensity: 1,
  medical_standard: 1500,
};

function catalogItem(overrides: Record<string, unknown> = {}) {
  return {
    preset_id: B2_PRESET_ID,
    preset_version: B2_PRESET_VERSION,
    display_name: "课堂 B2 候选（联调）",
    status: "candidate",
    teacher_confirmed: false,
    synthetic: true,
    sample_count: 3000,
    baseline,
    ...overrides,
  };
}

function preset(overrides: Record<string, unknown> = {}): B2Preset {
  return readB2Preset([catalogItem(overrides)]);
}

function bracketsWan(base: B2PresetBaseline = baseline): TaxBracket[] {
  return base.rates.map((rate, index) => ({
    rate,
    upTo: index === base.rates.length - 1 ? null : base.thresholds[index] / WAN_YUAN_TO_YUAN,
  }));
}

function b2Input({
  classroom = {},
  brackets = bracketsWan(),
}: {
  classroom?: Partial<ClassroomSettings>;
  brackets?: TaxBracket[];
} = {}) {
  return createSimulationInput({
    scenario: "baseline",
    strength: baseline.intensity,
    amount: 0,
    intervention: 15,
    ...classroom,
  }, brackets);
}

describe("B2 工程预设目录", () => {
  it("读取候选目录元数据与 baseline，并保留所有展示字段", () => {
    const item = preset();
    expect(item).toMatchObject({
      presetId: B2_PRESET_ID,
      presetVersion: B2_PRESET_VERSION,
      displayName: "课堂 B2 候选（联调）",
      status: "candidate",
      teacherConfirmed: false,
      synthetic: true,
      sampleCount: 3000,
    });
    expect(item.baseline).toEqual(baseline);
  });

  it.each([
    [{ preset_version: "5.4A-0" }, "preset_version_mismatch"],
    [{ status: "test_only" }, "preset_version_mismatch"],
    [{ teacher_confirmed: true }, "preset_version_mismatch"],
  ] as const)("拒绝不匹配的版本、候选或教师确认状态 %#", (overrides, code) => {
    let error: unknown;
    try {
      preset(overrides);
    } catch (caught) {
      error = caught;
    }
    expect(error).toBeInstanceOf(B2PresetError);
    expect(error).toMatchObject({
      code,
      metadata: {
        presetVersion: "preset_version" in overrides
          ? overrides.preset_version
          : B2_PRESET_VERSION,
      },
    });
    expect((error as Error).message).toContain("请更新");
  });

  it("目录缺失、条目缺失、元数据缺失或 baseline 缺值时明确拒绝", () => {
    expect(() => readB2Preset({})).toThrow(expect.objectContaining({ code: "catalog_missing" }));
    expect(() => readB2Preset([catalogItem({ preset_id: "classroom" })]))
      .toThrow(expect.objectContaining({ code: "catalog_entry_missing" }));
    const missingField = catalogItem();
    delete (missingField as Partial<typeof missingField>).sample_count;
    expect(() => readB2Preset([missingField]))
      .toThrow(expect.objectContaining({ code: "catalog_metadata_missing" }));
    expect(() => readB2Preset([catalogItem({ baseline: { ...baseline, rates: [0.05, 0.1] } })]))
      .toThrow(expect.objectContaining({ code: "catalog_baseline_missing" }));
    expect(() => readB2Preset([catalogItem({ baseline: { ...baseline, medical_standard: null } })]))
      .toThrow(expect.objectContaining({ code: "catalog_baseline_missing" }));
  });
});

describe("B2 精简请求", () => {
  it("未修改时只构造允许的顶层字段并发送空 policy，不带本地样本或旧请求对象", () => {
    const request = buildPresetComparisonRequest(b2Input(), preset(), baseline.medical_standard);
    expect(request).toEqual({
      preset_id: B2_PRESET_ID,
      preset_version: B2_PRESET_VERSION,
      years: 50,
      intervention_year: 15,
      policy: {},
      output_level: "summary",
      cache: true,
    });
    expect(Object.keys(request).sort()).toEqual([
      "cache",
      "intervention_year",
      "output_level",
      "policy",
      "preset_id",
      "preset_version",
      "years",
    ]);
    const encoded = JSON.stringify(request);
    for (const forbidden of [
      "households",
      "accounts",
      "baseline",
      "grouping",
      "amount",
      "donation_yuan",
      "donation_base_rate",
      "seed",
      "mode",
    ]) {
      expect(encoded).not.toContain('"' + forbidden + '"');
    }
  });

  it("捐赠强度按 0～2 倍数直接发送，1 倍沿用目录基准，不换算为百分比", () => {
    expect(buildPresetComparisonRequest(
      b2Input({ classroom: { scenario: "donation", strength: 1 } }),
      preset(),
      baseline.medical_standard,
    ).policy).toEqual({});
    expect(buildPresetComparisonRequest(
      b2Input({ classroom: { scenario: "donation", strength: 2 } }),
      preset(),
      baseline.medical_standard,
    ).policy).toEqual({ intensity: 2 });
    expect(buildPresetComparisonRequest(
      b2Input({ classroom: { scenario: "donation", strength: 0 } }),
      preset(),
      baseline.medical_standard,
    ).policy).toEqual({ intensity: 0 });
    expect(buildPresetComparisonRequest(
      b2Input({ classroom: { scenario: "donation", strength: 0.1 } }),
      preset(),
      baseline.medical_standard,
    ).policy.intensity).toBe(0.1);
  });

  it("政策实施年份按原值传递 0、15、50 年，并拒绝越界或小数年份", () => {
    for (const intervention of [0, 15, 50]) {
      const request = buildPresetComparisonRequest(
        b2Input({ classroom: { intervention } }),
        preset(),
        baseline.medical_standard,
      );
      expect(request.intervention_year).toBe(intervention);
    }
    for (const intervention of [-1, 51, 15.5, Number.NaN]) {
      expect(() => buildPresetComparisonRequest(
        b2Input({ classroom: { intervention } }),
        preset(),
        baseline.medical_standard,
      )).toThrow("政策实施年份必须是 0 至 50 的整数");
    }
  });

  it("税率以 0～1 小数原样发送，门槛以首年元额原样发送，不二次换算", () => {
    const brackets = cloneTaxBrackets(bracketsWan());
    brackets[0] = { ...brackets[0], rate: 0.06 };
    const rates = buildPresetComparisonRequest(
      b2Input({ classroom: { scenario: "redistribution" }, brackets }),
      preset(),
      baseline.medical_standard,
    );
    expect(rates.policy).toEqual({ rates: [0.06, 0.1, 0.2, 0.3, 0.35] });

    const thresholds = cloneTaxBrackets(bracketsWan());
    thresholds[1] = { ...thresholds[1], upTo: 14.5 };
    const thresholdRequest = buildPresetComparisonRequest(
      b2Input({ classroom: { scenario: "redistribution" }, brackets: thresholds }),
      preset(),
      baseline.medical_standard,
    );
    expect(thresholdRequest.policy).toEqual({ thresholds: [36000, 145000, 300000, 420000] });
  });

  it("组合覆盖只发送相对目录 baseline 变化的三项，不自动抄入推荐值", () => {
    const brackets = cloneTaxBrackets(bracketsWan());
    brackets[4] = { ...brackets[4], rate: 0.4 };
    const request = buildPresetComparisonRequest(
      b2Input({ classroom: { scenario: "donation", strength: 2 }, brackets }),
      preset(),
      3000,
    );
    expect(request.policy).toEqual({
      rates: [0.05, 0.1, 0.2, 0.3, 0.4],
      medical_standard: 3000,
      intensity: 2,
    });
  });

  it("政策情景恢复为基准或全部参数回到目录 baseline 时发送空 policy", () => {
    const input = b2Input({ classroom: { scenario: "donation", strength: 1 } });
    expect(buildPresetComparisonRequest(input, preset(), baseline.medical_standard).policy).toEqual({});
    expect(buildPresetComparisonRequest(
      b2Input({ classroom: { scenario: "baseline", strength: 2 }, brackets: [
        { rate: 0.06, upTo: 4 },
        { rate: 0.1, upTo: 14.4 },
        { rate: 0.2, upTo: 30 },
        { rate: 0.3, upTo: 42 },
        { rate: 0.35, upTo: null },
      ] }),
      preset(),
      3000,
    ).policy).toEqual({});
  });

  it("税率上下 5 个百分点按目录 baseline 而不是本地默认值校验", () => {
    const shiftedBaseline: B2PresetBaseline = {
      ...baseline,
      rates: [0.08, 0.13, 0.22, 0.31, 0.36],
    };
    const customPreset = preset({ baseline: shiftedBaseline });
    const brackets = cloneTaxBrackets(bracketsWan(shiftedBaseline));
    brackets[0] = { ...brackets[0], rate: 0.14 };
    expect(() => buildPresetComparisonRequest(
      b2Input({ brackets }),
      customPreset,
      shiftedBaseline.medical_standard,
    )).toThrow("目录基准 8% 上下 5 个百分点");
  });

  it("B2 草稿以目录 baseline 初始化并清零隐藏的固定金额", () => {
    const draft = createB2Draft(preset());
    expect(draft.classroom).toEqual({
      scenario: "baseline",
      strength: 1,
      amount: 0,
      intervention: 15,
    });
    expect(draft.taxBrackets).toEqual(bracketsWan());
    expect(draft.medicalStandard).toBe(1500);
    expect(sameB2Baseline(draft.preset.baseline, baseline)).toBe(true);
  });
});

it("目录区分家庭样本和总人口，拒绝矛盾户数及非法人口", () => {
  const entry = preset({ household_count: 3000, population_count: 7765 });
  expect(entry.householdCount).toBe(entry.sampleCount);
  expect(entry.populationCount).toBe(7765);
  expect(preset({ population_count: 0 }).populationCount).toBe(0);
  expect(preset().populationCount).toBeUndefined();
  expect(() => preset({ household_count: 2999 })).toThrow("户数不一致");
  expect(() => preset({ population_count: -1 })).toThrow("非负整数");
});
