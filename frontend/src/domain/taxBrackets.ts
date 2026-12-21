import type { ClassroomSettings } from "../data";

export const TAX_BRACKET_COUNT = 5;
export const TAX_THRESHOLD_UNIT = "万元/户/年";
export const TAX_RATE_UNIT = "比率（0～1）";
export const WAN_YUAN_TO_YUAN = 10000;

const INITIAL_RATES = [0.05, 0.10, 0.20, 0.30, 0.35] as const;

export interface TaxBracket {
  /** 累计应税收入上限，万元/户/年；undefined 表示门槛待提供，null 表示无上限。 */
  upTo?: number | null;
  /** 边际税率，内部统一保存为 0～1 的比率，界面再按百分数显示和输入。 */
  rate: number;
}

// 四个门槛尚无确认依据，必须保留为 undefined；最后一档明确为无上限。
export const DEFAULT_TAX_BRACKETS: readonly TaxBracket[] = [
  { upTo: undefined, rate: 0.05 },
  { upTo: undefined, rate: 0.10 },
  { upTo: undefined, rate: 0.20 },
  { upTo: undefined, rate: 0.30 },
  { upTo: null, rate: 0.35 },
];

export interface TaxValidationIssue {
  bracket: number | null;
  field: "brackets" | "upTo" | "rate" | "rateOrder";
  severity: "error";
  message: string;
}

// 只校验输入结构，不计算税额、税率结果或任何经济模型数值。
export function validateTaxBrackets(
  brackets: readonly TaxBracket[],
  referenceRates: readonly number[] = INITIAL_RATES,
  referenceLabel = "初始值",
): TaxValidationIssue[] {
  const issues: TaxValidationIssue[] = [];
  if (brackets.length !== TAX_BRACKET_COUNT) {
    issues.push({
      bracket: null,
      field: "brackets",
      severity: "error",
      message: "税率配置必须包含五档，当前为 " + brackets.length + " 档。",
    });
  }

  brackets.forEach((bracket, index) => {
    if (!Number.isFinite(bracket.rate) || bracket.rate < 0 || bracket.rate > 1) {
      issues.push({
        bracket: index,
        field: "rate",
        severity: "error",
        message: "第 " + (index + 1) + " 档税率须在 0%～100% 之间（内部比率 0～1）。",
      });
    } else if (index < referenceRates.length
      && Number.isFinite(referenceRates[index])
      && (bracket.rate < referenceRates[index] - 0.05 - 1e-12
        || bracket.rate > referenceRates[index] + 0.05 + 1e-12)) {
      issues.push({
        bracket: index,
        field: "rate",
        severity: "error",
        message: "第 " + (index + 1) + " 档税率只能在" + referenceLabel + " "
          + rateToPercent(referenceRates[index]) + "% 上下 5 个百分点内调整。",
      });
    }
    const isLast = index === brackets.length - 1;
    if (isLast && bracket.upTo !== null) {
      issues.push({
        bracket: index,
        field: "upTo",
        severity: "error",
        message: "最后一档上限必须为空，表示无上限。",
      });
    } else if (!isLast && bracket.upTo === null) {
      issues.push({
        bracket: index,
        field: "upTo",
        severity: "error",
        message: "只有最后一档可以无上限，第 " + (index + 1) + " 档须填写上限。",
      });
    }
    if (!isLast && typeof bracket.upTo === "number" && (!Number.isFinite(bracket.upTo) || bracket.upTo <= 0)) {
      issues.push({
        bracket: index,
        field: "upTo",
        severity: "error",
        message: "第 " + (index + 1) + " 档上限须为大于 0 的数值，单位 " + TAX_THRESHOLD_UNIT + "。",
      });
    }
  });

  let previousLimit: { index: number; value: number } | null = null;
  brackets.forEach((bracket, index) => {
    if (index === brackets.length - 1 || typeof bracket.upTo !== "number") return;
    if (previousLimit && bracket.upTo <= previousLimit.value) {
      issues.push({
        bracket: index,
        field: "upTo",
        severity: "error",
        message: "第 " + (index + 1) + " 档上限须高于第 " + (previousLimit.index + 1) + " 档的 "
          + previousLimit.value + " " + TAX_THRESHOLD_UNIT + "。",
      });
    }
    if (previousLimit === null || bracket.upTo > previousLimit.value) {
      previousLimit = { index, value: bracket.upTo };
    }
  });

  for (let index = 1; index < brackets.length; index++) {
    const previous = brackets[index - 1];
    const current = brackets[index];
    if (Number.isFinite(previous.rate) && Number.isFinite(current.rate)
      && (current.rate <= previous.rate)) {
      issues.push({
        bracket: index,
        field: "rateOrder",
        severity: "error",
        message: "第 " + (index + 1) + " 档税率必须高于第 " + index + " 档税率。",
      });
    }
  }
  return issues;
}

export function rateToPercent(rate: number) {
  return Math.round(rate * 100 * 1e9) / 1e9;
}

export function percentToRate(percent: number) {
  return Math.round(percent / 100 * 1e9) / 1e9;
}

export function cloneTaxBrackets(brackets: readonly TaxBracket[]): TaxBracket[] {
  return brackets.map(bracket => ({ ...bracket }));
}

// 能力声明使用稳定键，五档税率和四个可空门槛分别声明，避免一项接入被误标为整组接入。
export function taxRateCapabilityKey(index: number) {
  return "tax" + index;
}

export function taxLimitCapabilityKey(index: number) {
  return "tax" + index + "Limit";
}

export interface SimulationInput {
  classroom: ClassroomSettings;
  taxBrackets: TaxBracket[];
  units: {
    taxRate: "ratio";
    taxThreshold: "yuan-per-household-year";
  };
}

// 统一提交对象只包含用户输入，不缓存或传递前端计算后的模型结果。
export function createSimulationInput(classroom: ClassroomSettings, taxBrackets: readonly TaxBracket[]): SimulationInput {
  return {
    classroom: { ...classroom },
    taxBrackets: taxBrackets.map(bracket => ({
      ...bracket,
      upTo: typeof bracket.upTo === "number" ? bracket.upTo * WAN_YUAN_TO_YUAN : bracket.upTo,
    })),
    units: {
      taxRate: "ratio",
      taxThreshold: "yuan-per-household-year",
    },
  };
}
