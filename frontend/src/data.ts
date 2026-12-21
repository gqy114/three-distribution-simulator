import { amountWan, totalWan } from "./domain/wealth";
import { FRAME_COUNT, yearsActive } from "./domain/timeline";
export type Scenario = "baseline" | "redistribution" | "donation";
export type ChartMode = "amount" | "share";
export type CompareView = "side" | "overlay" | "effect";
export type Theme = "console" | "projection";
export interface ClassroomSettings {
  scenario: Scenario;
  strength: number;
  amount: number;
  intervention: number;
}

export interface ConductionFields {
  effectiveTaxRate?: number | null;
  taxableIncome?: number | null;
  taxPaid?: number | null;
  socialSecurityFund?: number | null;
  socialSecurityIncome?: number | null;
  socialSecurityUse?: number | null;
  savings?: number | null;
  propertyIncome?: number | null;
}

/** 后端 Metric 对象：值、单位、可用性与原因；不可用时 value 为 null。 */
export interface BackendMetric {
  value: number | null;
  unit: string;
  available: boolean;
  reason: string | null;
}

export interface GroupFrame extends ConductionFields {
  label: string;
  code: string;
  color: string;
  ink: string;
  assets?: number;
  /** 净财富占比；后端声明财富结构不适合可视化时为 null，不得以 0 代替。 */
  wealthShare: number | null;
  wealthShareAvailable?: boolean;
  wealthShareReason?: string | null;
  households: number;
  householdShare: number;
  /** 净财富（万元），后端与财富占比同口径；仅后端数据提供 */
  netWealthWan?: number | null;
  /** 加权人口数与占比；不可用时为 null，图表必须显示不可用而不是回退户数 */
  population?: number | null;
  populationShare?: number | null;
  populationAvailable?: boolean;
  populationShareAvailable?: boolean;
  /** 后端原始 Metric 对象，保留单位与不可用原因 */
  metrics?: Record<string, BackendMetric>;
}

export interface YearFrame {
  year: number;
  totalAssets?: number;
  totalHouseholds: number;
  totalNetWealthWan?: number | null;
  wealthBasis?: "gross_assets" | "net_wealth";
  wealthSharesVisualizable?: boolean;
  wealthSharesReason?: string | null;
  /** 帧级年度流量/余额，前端统一换算为万元。 */
  socialSecurityFund?: number | null;
  socialSecurityUse?: number | null;
  medicalBalance?: number | null;
  /** 后端原始 Metric 对象，保留单位与不可用原因。 */
  metrics?: Record<string, BackendMetric>;
  groups: GroupFrame[];
}

export interface GovernmentFunding {
  taxTotal: number | null;
  newMedicalAllocation: number | null;
  medicalOpeningBalance: number | null;
  medicalAvailableFunds: number | null;
  medicalDemand: number | null;
  perEligibleHousehold: number | null;
  paymentCoverage: number | null;
  medicalActualPayment: number | null;
  medicalRecipientHouseholds: number | null;
  medicalRecipientWeight: number | null;
  medicalShortfall: number | null;
  medicalClosingBalance: number | null;
  otherGovernmentClosingBalance: number | null;
}

export interface CharityFunding {
  openingBalance: number | null;
  newDonations: number | null;
  perEligibleHousehold: number | null;
  householdTransfers: number | null;
  otherSupportedExpenses: number | null;
  closingBalance: number | null;
}

/** 年度资金流，数组下标 i 对应第 i+1 年；第 0 年没有年度资金流。 */
export interface FundingFlow {
  year: number;
  government: GovernmentFunding;
  charity: CharityFunding;
}

export interface FundingSeries {
  baseline: FundingFlow[];
  intervention: FundingFlow[];
}

export const GROUPS = [
  { label: "低收入", code: "01", color: "#85f4db", ink: "#00655e" },
  { label: "中低收入", code: "02", color: "#51a6f1", ink: "#2e6da8" },
  { label: "中等收入", code: "03", color: "#8a9eff", ink: "#475dc3" },
  { label: "中高收入", code: "04", color: "#b094ff", ink: "#7350aa" },
  { label: "高收入", code: "05", color: "#e0a8fa", ink: "#863b99" },
];

export const SCENARIOS: { id: Scenario; code: string; label: string; description: string }[] = [
  { id: "baseline", code: "A", label: "基准情景", description: "维持干预前规则，政策始终不调整。" },
  { id: "redistribution", code: "B", label: "再分配", description: "维持原有制度框架，从政策年份起调整所得税与社保医保。" },
  { id: "donation", code: "C", label: "叠加捐赠", description: "在 B 的政策调整基础上，从同一政策年份起调整高收入家庭的公益捐赠。" },
];

export const STAGES = [
  { code: "01", title: "初次分配", path: ["劳动与资产收益", "家庭收入", "财富积累"], links: [{ label: "取得收入", kind: "market" }, { label: "收入积累", kind: "market" }], description: "家庭从劳动和资产取得收入，再积累财富。" },
  { code: "02", title: "再分配", path: ["缴税家庭", "政府账户", "低收入家庭"], links: [{ label: "所得税", kind: "tax" }, { label: "社保医保支持", kind: "support" }], description: "所得税进入政府账户，部分税收用于低收入家庭的社保医保。" },
  { code: "03", title: "第三次分配", path: ["高收入家庭", "公益机构", "获得帮助的家庭"], links: [{ label: "公益捐赠", kind: "donation" }, { label: "公益支持", kind: "donation" }], description: "教学情景演示由高收入家庭捐赠，经公益机构提供支持。" },
];

export const CLASS_QUESTIONS = [
  { id: "lowWealth", kind: "distribution", label: "低收入组财富", text: "实施捐赠政策后，与基准情景相比，低收入组的财富占比有什么不同？" },
  { id: "incomeStructure", kind: "distribution", label: "收入结构", text: "实施政策后，与基准情景相比，中等收入组的人口占比有什么不同？" },
  { id: "totalAssets", kind: "total", label: "总体财富", text: "实施政策后，与基准情景相比，家庭总资产的差距怎样随时间变化？" },
] as const;

export type ClassroomQuestion = (typeof CLASS_QUESTIONS)[number];
export type ClassroomQuestionKind = ClassroomQuestion["kind"];

// 总量问题只有在当前数据确实出现显著总量差异时才进入课堂问题清单。
export function availableClassQuestions(totalAssetsVaries: boolean): ClassroomQuestion[] {
  return CLASS_QUESTIONS.filter(question => question.kind === "distribution" || totalAssetsVaries);
}

export { LAST_YEAR } from "./domain/timeline";
export const CLASSROOM_DEFAULTS: ClassroomSettings = { scenario: "donation", strength: 1, amount: 5000, intervention: 15 };

// 演示人口夹具只服务开发预览，明确不是正式人口统计。人口数与户数分开计算。
export const DEMO_PERSONS_PER_HOUSEHOLD = [2.6, 2.4, 2.2, 2, 1.6] as const;

// 离线教学曲线仅供图表演示。正式情景读取后端结算结果。
export function demoTimeline(settings: ClassroomSettings): YearFrame[] {
  const initialAssets = [1200, 3300, 6900, 7200, 11400];
  const annualTrends = [.024, .028, .032, .036, .041];
  return Array.from({ length: FRAME_COUNT }, (_, year) => {
    const elapsed = yearsActive(year, settings.intervention);
    const activation = 1 - Math.exp(-elapsed / 11);
    const donationIntensity = settings.scenario === "donation"
      ? settings.strength * (1 - Math.exp(-settings.amount / 6500))
      : 0;
    const response = settings.scenario === "baseline"
      ? (.16 + 0) * (1 - Math.exp(-(year + 1) / 11))
      : (.16 + donationIntensity) * activation;
    const assets = initialAssets.map((amount, index) => amount * (1 + annualTrends[index]) ** year);
    const redistributed = assets[4] * response * .28;
    assets[0] += redistributed * .7;
    assets[1] += redistributed * .3;
    assets[4] -= redistributed;

    const households = [
      Math.round(540 + year * 1.4 - response * 280),
      Math.round(780 - year * .8 - response * 90),
      Math.round(870 - year * 1.4 + response * 300),
      Math.round(540 + year * .4 + response * 70),
    ];
    households.push(3000 - households.reduce((sum, value) => sum + value, 0));
    const populations = households.map((count, index) => count * DEMO_PERSONS_PER_HOUSEHOLD[index]);
    const totalPopulation = populations.reduce((sum, value) => sum + value, 0);
    const totalAssets = assets.reduce((sum, value) => sum + value, 0);
    const groups = GROUPS.map((group, index) => ({
      ...group,
      assets: assets[index],
      wealthShare: assets[index] / totalAssets,
      wealthShareAvailable: true,
      wealthShareReason: null,
      households: households[index],
      householdShare: households[index] / 3000,
      population: populations[index],
      populationShare: populations[index] / totalPopulation,
      populationAvailable: true,
      populationShareAvailable: true,
    }));
    return {
      year,
      totalAssets,
      totalHouseholds: 3000,
      wealthSharesVisualizable: true,
      wealthSharesReason: null,
      groups,
    };
  });
}

/**
 * 双情景结果。baseline 表示维持干预前规则、政策始终不调整的路径，
 * intervention 表示从政策实施年份起采用所选规则的路径。正式结果由后端适配器提供。
 */
export interface WorldFrames {
  baseline: YearFrame[];
  intervention: YearFrame[];
}

// 离线结果只用于开发展示，使用同一套双情景接口，不代表正式模型基准。
export function demoWorldFrames(settings: ClassroomSettings): WorldFrames {
  const baseline = demoTimeline({ ...settings, scenario: "baseline" });
  const proposed = demoTimeline(settings);
  return {
    baseline,
    intervention: proposed.map((frame, year) => year <= settings.intervention
      ? baseline[year]
      : frame),
  };
}

export type EffectMetric = "midPopulation" | "lowWealth" | "highWealth" | "midHouseholds" | "lowHouseholds" | "totalAssets";
export const EFFECT_METRICS: {
  id: EffectMetric;
  label: string;
  group?: number;
  kind: "wealth" | "population" | "household" | "totalAssets";
  unit: "百分点" | "万元";
}[] = [
  { id: "lowWealth", label: "低收入组财富占比", group: 0, kind: "wealth", unit: "百分点" },
  { id: "highWealth", label: "高收入组财富占比", group: 4, kind: "wealth", unit: "百分点" },
  { id: "midPopulation", label: "中等收入组人口占比", group: 2, kind: "population", unit: "百分点" },
  { id: "midHouseholds", label: "中等收入组户数占比", group: 2, kind: "household", unit: "百分点" },
  { id: "lowHouseholds", label: "低收入组户数占比", group: 0, kind: "household", unit: "百分点" },
  { id: "totalAssets", label: "家庭总资产", kind: "totalAssets", unit: "万元" },
];

// 政策效果 = 同一年份、同一收入群体的政策干预情景减基准情景。占比类单位为百分点。
export function metricValue(frame: YearFrame, metric: EffectMetric) {
  const entry = EFFECT_METRICS.find(item => item.id === metric)!;
  if (entry.kind === "totalAssets") return totalWan(frame);
  const group = frame.groups[entry.group!];
  if (entry.kind === "wealth") return wealthShareUnavailableReason(frame, group) ? null : group.wealthShare;
  if (entry.kind === "population") return group.populationShareAvailable ? group.populationShare ?? null : null;
  return group.householdShare;
}

export function metricRawDifference(current: YearFrame, reference: YearFrame, metric: EffectMetric): number | null {
  const entry = EFFECT_METRICS.find(item => item.id === metric)!;
  const currentValue = metricValue(current, metric);
  const referenceValue = metricValue(reference, metric);
  if (currentValue === null || referenceValue === null) return null;
  const raw = currentValue - referenceValue;
  return entry.kind === "totalAssets" ? raw : raw * 100;
}

export function effectPoints(frames: WorldFrames, metric: EffectMetric): Array<number | null> {
  return frames.intervention.map((frame, index) => metricRawDifference(frame, frames.baseline[index], metric));
}

export const money = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 0 });
export const percent = new Intl.NumberFormat("zh-CN", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function formatShare(value: number | null | undefined, unavailable = "不可用") {
  return typeof value === "number" && Number.isFinite(value) ? percent.format(value) : unavailable;
}

export function wealthShareUnavailableReason(frame: YearFrame, group?: GroupFrame | null) {
  if (frame.wealthSharesVisualizable === false) {
    return frame.wealthSharesReason || "后端声明当前帧的净财富占比不可视化";
  }
  if (frame.wealthSharesReason && frame.groups.every(entry => entry.wealthShare === null)) {
    return frame.wealthSharesReason;
  }
  if (group && (group.wealthShare === null || group.wealthShareAvailable === false)) {
    return group.wealthShareReason || frame.wealthSharesReason || "该组净财富占比不可用";
  }
  return null;
}

export function hasVisualizableWealthShares(frame: YearFrame) {
  return frame.wealthSharesVisualizable !== false && totalWan(frame) > 0 && frame.groups.every(group =>
    amountWan(group, frame) >= 0 &&
    typeof group.wealthShare === "number"
    && Number.isFinite(group.wealthShare) && group.wealthShare >= 0
    && group.wealthShareAvailable !== false,
  );
}
