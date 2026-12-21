import { validateTaxBrackets } from "./taxBrackets";
import type { SimulationInput } from "./taxBrackets";
import {
  TEACHING_ACCOUNTS,
  TEACHING_BASELINE_INTENSITY,
  TEACHING_BASELINE_MEDICAL_STANDARD,
  TEACHING_BASELINE_RATES,
  TEACHING_BASELINE_SPENDING_FRACTION,
  TEACHING_BASELINE_THRESHOLDS,
  TEACHING_GROUPING,
  TEACHING_HOUSEHOLDS,
  TEACHING_SAMPLE_SEED,
  TEACHING_SAMPLE_YEARS,
} from "./classroomSample";
import type { TeachingHousehold } from "./classroomSample";

export interface ComparisonRequest {
  years: number;
  seed: number;
  households: readonly TeachingHousehold[];
  accounts: typeof TEACHING_ACCOUNTS;
  baseline: {
    rates: number[];
    thresholds: number[];
    intensity: number;
    wealth_basis: "net_wealth";
    debt_half_width: number;
    tax_base: "primary_income";
    deduction: "same_year_no_carry";
    tax_schedule: "five_bracket";
    medical_standard: number;
    medical_scope: "low";
    medical_surplus: "carry";
    charity: "cash_equal_low";
    spending_fraction: typeof TEACHING_BASELINE_SPENDING_FRACTION;
    donation_funding: "liquid_before_deduction";
    donation_yuan: number;
  };
  grouping: typeof TEACHING_GROUPING;
  intervention_year: number;
  policy: {
    rates?: number[];
    thresholds?: number[];
    intensity?: number;
  };
  cache: boolean;
  output_level: "summary" | "full";
  mode: "ordinary";
}

export interface BuildComparisonRequestOptions {
  outputLevel?: "summary" | "full";
  cache?: boolean;
  years?: number;
  seed?: number;
}

// 基础样本请求包含未改变的税率，固定捐赠金额也同时作用于两边。
// 这里只列出实际偏离基准的政策，不能用请求里是否存在字段判断。
export function localPolicyChanges(input: SimulationInput): ComparisonRequest["policy"] {
  const { baseline, policy } = buildComparisonRequest(input);
  const changes: ComparisonRequest["policy"] = {};
  if (policy.rates?.some((rate, i) => rate !== baseline.rates[i])) changes.rates = policy.rates;
  if (policy.thresholds?.some((limit, i) => limit !== baseline.thresholds[i])) changes.thresholds = policy.thresholds;
  if (policy.intensity !== undefined && policy.intensity !== baseline.intensity) changes.intensity = policy.intensity;
  return changes;
}

function finiteNonNegative(value: number, field: string) {
  if (!Number.isFinite(value) || value < 0) {
    throw new Error(field + " 必须是非负有限数值");
  }
  return value;
}

function policyRates(input: SimulationInput, issues: ReturnType<typeof validateTaxBrackets>) {
  if (issues.length > 0) throw new Error(issues[0].message);
  return input.taxBrackets.map(bracket => bracket.rate);
}

/**
 * 前四档门槛在界面未填完整时不提交政策门槛，让后端沿用基准门槛；
 * 四项均已填写时按元提交，不能再乘一次 10000。
 */
function explicitPolicyThresholds(input: SimulationInput) {
  const limits = input.taxBrackets.slice(0, 4).map(bracket => bracket.upTo);
  if (!limits.every((value): value is number => typeof value === "number" && Number.isFinite(value))) {
    return undefined;
  }
  return limits;
}

export function buildComparisonRequest(
  input: SimulationInput,
  options: BuildComparisonRequestOptions = {},
): ComparisonRequest {
  const years = options.years ?? TEACHING_SAMPLE_YEARS;
  if (!Number.isInteger(years) || years < 0 || years > 50) {
    throw new Error("years 必须是 0 至 50 的整数");
  }
  const interventionYear = Math.trunc(input.classroom.intervention);
  if (!Number.isFinite(input.classroom.intervention) || input.classroom.intervention !== interventionYear
    || interventionYear < 0 || interventionYear > years) {
    throw new Error("政策实施年份必须是 0 至 " + years + " 的整数");
  }
  const donationYuan = finiteNonNegative(input.classroom.amount, "基准捐赠金额");
  const strength = finiteNonNegative(input.classroom.strength, "慈善捐赠力度");
  if (strength > 2) throw new Error("慈善捐赠力度必须在 0 至 2 倍之间");
  const validationIssues = validateTaxBrackets(input.taxBrackets);
  const rates = policyRates(
    input,
    validationIssues.filter(issue => issue.severity === "error"
      && (issue.field === "rate" || issue.field === "rateOrder" || issue.field === "brackets")),
  );
  const thresholds = explicitPolicyThresholds(input);
  const thresholdIssue = validationIssues.find(issue => issue.severity === "error" && issue.field === "upTo");
  if (thresholdIssue) throw new Error(thresholdIssue.message);

  const baseline = {
    rates: [...TEACHING_BASELINE_RATES],
    thresholds: [...TEACHING_BASELINE_THRESHOLDS],
    intensity: TEACHING_BASELINE_INTENSITY,
    wealth_basis: "net_wealth" as const,
    debt_half_width: 0,
    tax_base: "primary_income" as const,
    deduction: "same_year_no_carry" as const,
    tax_schedule: "five_bracket" as const,
    medical_standard: TEACHING_BASELINE_MEDICAL_STANDARD,
    medical_scope: "low" as const,
    medical_surplus: "carry" as const,
    charity: "cash_equal_low" as const,
    spending_fraction: TEACHING_BASELINE_SPENDING_FRACTION,
    donation_funding: "liquid_before_deduction" as const,
    donation_yuan: donationYuan,
  };

  const policy: ComparisonRequest["policy"] = {};
  if (input.classroom.scenario !== "baseline") {
    policy.rates = rates;
    if (thresholds) policy.thresholds = thresholds;
    if (input.classroom.scenario === "donation") {
      // 接口契约把 intensity 定义为倍数，按 UI 数值透传，不套用税率换算。
      policy.intensity = strength;
    }
  }

  return {
    years,
    seed: options.seed ?? TEACHING_SAMPLE_SEED,
    households: TEACHING_HOUSEHOLDS,
    accounts: { ...TEACHING_ACCOUNTS },
    baseline,
    grouping: TEACHING_GROUPING,
    intervention_year: interventionYear,
    policy,
    cache: options.cache ?? true,
    output_level: options.outputLevel ?? "summary",
    mode: "ordinary",
  };
}

/**
 * 供测试和检查使用：列出请求里绝不应出现的 UI 别名。
 * 真正的请求类型本身只包含已映射的契约字段。
 */
export const FORBIDDEN_UI_ALIASES = [
  "tax0",
  "tax1",
  "tax2",
  "tax3",
  "tax4",
  "tax0Limit",
  "tax1Limit",
  "tax2Limit",
  "tax3Limit",
  "strength",
  "amount",
  "intervention",
  "recommendedValue",
  "donation_base_rate",
] as const;
