export type Scenario = "baseline" | "redistribution" | "donation";
export type ChartMode = "amount" | "share" | "low";
export type Theme = "console" | "projection";
export interface ClassroomSettings {
  scenario: Scenario;
  strength: number;
  amount: number;
  intervention: number;
}

export const GROUPS = [
  { label: "低收入", code: "01", color: "#85f4db", ink: "#00655e" },
  { label: "中低收入", code: "02", color: "#51a6f1", ink: "#377ab9" },
  { label: "中等收入", code: "03", color: "#8a9eff", ink: "#475dc3" },
  { label: "中高收入", code: "04", color: "#b094ff", ink: "#7350aa" },
  { label: "高收入", code: "05", color: "#e0a8fa", ink: "#863b99" },
];

export const SCENARIOS: { id: Scenario; code: string; label: string; description: string }[] = [
  { id: "baseline", code: "A", label: "基准", description: "观察劳动与资产收益随时间累积。" },
  { id: "redistribution", code: "B", label: "再分配", description: "观察所得税与社保医保的示意效果。" },
  { id: "donation", code: "C", label: "叠加捐赠", description: "在再分配情景上加入公益捐赠。" },
];

export const STAGES = [
  { code: "01", title: "初次分配", path: ["劳动与资产收益", "家庭收入", "财富积累"], links: [{ label: "取得收入", kind: "market" }, { label: "收入积累", kind: "market" }], description: "家庭从劳动和资产取得收入，再积累财富。" },
  { code: "02", title: "再分配", path: ["应税家庭", "政府账户", "低收入户社保医保"], links: [{ label: "所得税", kind: "tax" }, { label: "社保医保支持", kind: "support" }], description: "所得税进入政府账户，部分税收用于低收入家庭的社保医保。" },
  { code: "03", title: "第三次分配", path: ["高收入家庭", "公益机构", "示例受益家庭"], links: [{ label: "公益捐赠", kind: "donation" }, { label: "公益支持", kind: "donation" }], description: "教学情景演示由高收入家庭捐赠，经公益机构提供支持。" },
];

export const CLASS_QUESTIONS = [
  { label: "低收入组财富", text: "政策生效后，低收入组的财富占比怎样变了？" },
  { label: "收入结构", text: "与第 0 年相比，中等收入组的户数占比有什么变化？" },
  { label: "总体财富", text: "从第 0 年到当前年份，家庭总资产如何变化？" },
];

export const LAST_YEAR = 50;
export const CLASSROOM_DEFAULTS: ClassroomSettings = { scenario: "donation", strength: 50, amount: 5000, intervention: 15 };
export const TAX_RATES = [5, 10, 20, 30, 35];

interface Parameter {
  key: string;
  label: string;
  value: string | number;
  basis: string;
}

interface EditableParameter extends Parameter {
  value: number;
  min: number;
  max: number;
  unit: string;
}

type ParameterCategory = {
  title: string;
  items: (Parameter | EditableParameter)[];
};

export function isEditable(parameter: Parameter): parameter is EditableParameter {
  return "unit" in parameter;
}

export const PARAMETERS: ParameterCategory[] = [
  {
    title: "人口与分组",
    items: [
      { key: "population", label: "五档家庭比例与收入门槛", value: "待老师确认", basis: "五档参考区间已记录，最终比例、分母和跨期分组规则待确认。" },
    ],
  },
  {
    title: "图表口径",
    items: [
      { key: "totalLine", label: "图一总量折线", value: "家庭总资产（五组之和）", basis: "折线与堆叠面积同源；GDP 指标、单位与统计期间待老师确认，且不作为财富占比分母。" },
      { key: "household", label: "图三统计口径", value: "家庭户数（3000 户样本）", basis: "人口权重、家庭人数及从户到人的换算方式待确认。" },
      { key: "cakeScale", label: "蛋糕整体尺寸", value: "按总资产相对情景峰值的平方根缩放", basis: "切片比例由当年五组资产份额决定。" },
    ],
  },
  {
    title: "收入与资产",
    items: [
      { key: "labor", label: "劳动收入年增长率", value: "5% / 年", basis: "老师已确认 · 2026-12-09 · 按基期收入逐年复利。" },
      { key: "returns", label: "固定资产收益率", value: "2% / 年", basis: "老师已确认 · 2026-12-09 · 基数为期初实际家庭财富，总额或净额口径待定。" },
      { key: "debt", label: "中间三组初始负债比例基准", value: "固定资产的 30%", basis: "老师已确认 · 2026-12-09 · 逐户取自身固定资产，扰动参数待校准。" },
    ],
  },
  {
    title: "所得税与社保医保",
    items: [
      ...TAX_RATES.map((value, index) => ({
        key: "tax" + index, label: "第 " + (index + 1) + " 档边际税率",
        value, min: value - 5, max: value + 5, unit: "%",
        basis: "老师已确认 · 2026-12-09 · 五级超额累进，各档允许上下 5 个百分点，须严格递增。界面步长仅供演示。",
      })),
      { key: "thresholds", label: "四个计税门槛", value: "待老师确认", basis: "税档由扣除后的应税收入决定，与社会收入阶层各有独立定义。" },
      { key: "social", label: "社保医保资金比例", value: "税收收入的 10%", basis: "老师已确认 · 2026-12-08 · 用于低收入家庭社保医保，分配与记账规则待确认。" },
      { key: "benefits", label: "社保医保给付标准", value: "1500 元 / 户（暂定）", basis: "现行参数清单 · 给付受专项余额约束，记账规则待确认。" },
    ],
  },
  {
    title: "公益捐赠",
    items: [
      { key: "deduction", label: "捐赠税务处理", value: "税前扣除，第一版无扣除上限", basis: "老师已确认 · 2026-12-08 · 扣除时点及超过可扣税基时的处理待确认。" },
      { key: "base", label: "捐赠力度范围与基准捐赠金额", value: "待老师确认", basis: "正式范围、逐户基准金额、公益机构路径及实际受益群体待确认。课堂画面使用示例。" },
    ],
  },
  {
    title: "家庭消费",
    items: [
      { key: "consumption", label: "消费函数与储蓄率", value: "待老师确认", basis: "家庭年度消费、储蓄规则及参数依据待确认。" },
    ],
  },
];

// These aggregate curves illustrate a change in the charts, without calculating household accounts.
export function demoTimeline(settings: ClassroomSettings) {
  const initialAssets = [1200, 3300, 6900, 7200, 11400];
  const annualTrends = [.024, .028, .032, .036, .041];
  return Array.from({ length: LAST_YEAR + 1 }, (_, year) => {
    const yearsActive = Math.max(0, year - settings.intervention + 1);
    const activation = 1 - Math.exp(-yearsActive / 11);
    const donationIntensity = settings.scenario === "donation"
      ? settings.strength / 100 * (1 - Math.exp(-settings.amount / 6500))
      : 0;
    const response = settings.scenario === "baseline" ? 0 : (.16 + donationIntensity) * activation;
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
    const totalAssets = assets.reduce((sum, value) => sum + value, 0);
    const groups = GROUPS.map((group, index) => ({
      ...group,
      assets: assets[index],
      wealthShare: assets[index] / totalAssets,
      households: households[index],
      householdShare: households[index] / 3000,
    }));
    return { year, totalAssets, totalHouseholds: 3000, groups };
  });
}

export type YearFrame = ReturnType<typeof demoTimeline>[number];
export const money = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 0 });
export const percent = new Intl.NumberFormat("zh-CN", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function shareDifference(current: number, reference: number) {
  return (Math.round(current * 1000) - Math.round(reference * 1000)) / 10;
}
