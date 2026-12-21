/**
 * 课堂联调固定样本。
 *
 * 这里的家庭、门槛与账户初值只用于把前端联调到真实后端计算接口，
 * 不代表现实家庭分布，也不是教师已经确认的正式参数。正式课堂用的
 * 分布、门槛与账户初值仍待老师确认，确认后只替换本文件中的样本来源。
 */
export const TEACHING_SAMPLE_NOTICE = "课堂联调固定样本：不代表现实家庭分布，也不是教师确认的正式参数。";

export const TEACHING_SAMPLE_SEED = 42;
export const TEACHING_SAMPLE_YEARS = 50;
export const TEACHING_HOUSEHOLD_COUNT = 3000;

export const TEACHING_BASELINE_RATES = [0.05, 0.1, 0.2, 0.3, 0.35] as const;
export const TEACHING_BASELINE_THRESHOLDS = [36000, 144000, 300000, 420000] as const;
export const TEACHING_BASELINE_INTENSITY = 1;
export const TEACHING_BASELINE_MEDICAL_STANDARD = 1500;

export const TEACHING_BASELINE_SPENDING_FRACTION = {
  low: 0.9,
  lower_mid: 0.8,
  mid: 0.7,
  upper_mid: 0.6,
  high: 0.5,
} as const;

export const TEACHING_ACCOUNTS = {
  medical: 0,
  government: 0,
  charity: 0,
} as const;

export const TEACHING_GROUPING = {
  mode: "fixed_initial",
  income_measure: "annual_income",
  update_timing: "each_snapshot",
} as const;

export interface TeachingHousehold {
  id: string;
  group: "low" | "lower_mid" | "mid" | "upper_mid" | "high";
  people: number;
  weight: number;
  labor0: number;
  savings: number;
  fixed_assets: number;
  epsilon: number;
}

const HOUSEHOLD_GROUPS: readonly TeachingHousehold["group"][] = [
  "low",
  "lower_mid",
  "mid",
  "upper_mid",
  "high",
];

function unitRandom(index: number, salt: number) {
  let value = Math.imul(index + 1, 0x9e3779b1) ^ Math.imul(salt, 0x85ebca6b);
  value = Math.imul(value ^ (value >>> 16), 0x21f0aaad);
  value = Math.imul(value ^ (value >>> 15), 0x735a2d97);
  return ((value ^ (value >>> 15)) >>> 0) / 4294967296;
}

/**
 * 生成确定性的 3000 户固定样本。重复调用得到同一批数据，仅用于联调。
 * 家庭 id 与五组轮转保证每组都有样本；金额以元计，epsilon 明确传 0。
 */
export function buildTeachingHouseholds(count = TEACHING_HOUSEHOLD_COUNT): TeachingHousehold[] {
  return Array.from({ length: count }, (_, index) => ({
    id: String(index),
    group: HOUSEHOLD_GROUPS[index % HOUSEHOLD_GROUPS.length],
    people: index % 4 + 1,
    weight: 1,
    labor0: 30000 * (1 + index % 5) + unitRandom(index, 1) * 10000,
    savings: unitRandom(index, 2) * 50000,
    fixed_assets: unitRandom(index, 3) * 200000,
    epsilon: 0,
  }));
}

export const TEACHING_HOUSEHOLDS: readonly TeachingHousehold[] = Object.freeze(buildTeachingHouseholds());
