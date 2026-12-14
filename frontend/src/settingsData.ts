import { CLASSROOM_DEFAULTS, LAST_YEAR, SCENARIOS, TAX_RATES } from "./data";

export const DEFAULT_RATES: Readonly<Record<string, number>> = Object.fromEntries(TAX_RATES.map((value, index) => ["tax" + index, value]));

type NumericClassroomKey = "strength" | "amount" | "intervention";
type Status = "confirmed" | "teaching" | "pending";
type Parameter = {
  key: string;
  label: string;
  technical: string;
  unit: string;
  status: Status;
  source?: string;
} & (
  | { kind: "number"; value: number; min: number; max: number; step: number; classroomKey?: NumericClassroomKey }
  | { kind: "scenario"; value?: never }
  | { kind: "reference"; value?: string }
);

export const CLASSROOM_FIELDS = {
  strength: { label: "慈善捐赠力度", min: 0, max: 100, step: 5, unit: "%", help: "力度越高，高收入家庭用于公益的资金通常越多。" },
  amount: { label: "基准捐赠金额", min: 0, max: 100000, step: 100, unit: "元", help: "用于估算高收入家庭捐赠的金额参考值。" },
  intervention: { label: "政策实施年份", min: 0, max: LAST_YEAR, step: 1, unit: "年", help: "从选定的仿真年份起加入政策。" },
} as const;

const teacher = "2026-12-09 教师确认记录（参数清单）";
const prototype = "现行课堂原型设定，适用范围限于本次教学模拟";

const classroomParameters: Parameter[] = (Object.keys(CLASSROOM_FIELDS) as NumericClassroomKey[]).map(key => ({
  ...CLASSROOM_FIELDS[key],
  key, classroomKey: key, kind: "number", value: CLASSROOM_DEFAULTS[key], status: "teaching", source: prototype,
  technical: { strength: "捐赠强度系数 λ（课堂以百分比显示）", amount: "基准捐赠绝对额", intervention: "政策实施起始年份（按仿真年份）" }[key],
}));

export const SETTINGS_GROUPS: { id: string; title: string; description: string; items: Parameter[] }[] = [
  {
    id: "population", title: "人口与收入结构", description: "决定实验中统计哪些家庭，以及怎样按收入分组。",
    items: [
      { key: "agent", kind: "reference", label: "按什么单位模拟", technical: "仿真主体", value: "家庭", unit: "户", status: "confirmed", source: teacher },
      { key: "population-share", kind: "reference", label: "五组各有多少家庭", technical: "收入分组初始比例", unit: "%", status: "pending" },
      { key: "income-thresholds", kind: "reference", label: "收入组的分界", technical: "收入分组阈值", unit: "待老师提供", status: "pending" },
    ],
  },
  {
    id: "wealth", title: "初始家庭财富", description: "说明实验开始时家庭的存款、资产和欠款。",
    items: [
      { key: "initial-assets", kind: "reference", label: "家庭起步时有多少资产", technical: "基期储蓄与固定资产联合分布", unit: "元", status: "pending" },
      { key: "debt", kind: "reference", label: "中间三组起步时的欠款比例", technical: "初始负债比例基准", value: "30%（按自身固定资产计）", unit: "%", status: "confirmed", source: teacher },
      { key: "debt-variation", kind: "reference", label: "各户欠款比例的差异", technical: "负债随机扰动及边界", unit: "百分点", status: "pending" },
    ],
  },
  {
    id: "growth", title: "收入增长与资产收益", description: "说明家庭通过劳动和持有资产获得的收入怎样增长。",
    items: [
      { key: "labor", kind: "reference", label: "劳动收入每年增长多少", technical: "劳动收入复利增长率", value: "5%", unit: "%／年", status: "confirmed", source: teacher },
      { key: "returns", kind: "reference", label: "资产每年带来多少收益", technical: "固定资产收益率，按期初实际家庭财富计", value: "2%", unit: "%／年", status: "confirmed", source: teacher },
    ],
  },
  {
    id: "tax", title: "所得税制度", description: "把要计税的收入分成几段，只对落在每段里的收入使用该段税率。",
    items: [
      ...TAX_RATES.map((value, index): Parameter => ({
        key: "tax" + index, kind: "number", label: "第 " + (index + 1) + " 档收入怎么缴税", technical: "第 " + (index + 1) + " 档边际税率",
        value, min: value - 5, max: value + 5, step: 0, unit: "%", status: "confirmed", source: teacher,
      })),
      { key: "tax-thresholds", kind: "reference", label: "各档缴税从多少收入开始", technical: "四个计税门槛", unit: "待老师提供", status: "pending" },
    ],
  },
  {
    id: "social", title: "社会保障制度", description: "说明多少所得税用于帮助低收入家庭参保和就医。",
    items: [
      { key: "social", kind: "reference", label: "多少税收用于社保医保", technical: "专项资金分配比例", value: "10%（按所得税收入计）", unit: "%", status: "confirmed", source: teacher },
      { key: "benefits", kind: "reference", label: "每户社保医保的支持标准", technical: "社保医保给付基准（受资金余额限制）", value: "1500 元／户", unit: "元／户", status: "teaching", source: "参数清单中的暂定给付标准" },
    ],
  },
  {
    id: "donation", title: "第三次分配机制", description: "课堂情景中公益捐赠的设置，以及捐赠如何参与计税。",
    items: [
      { key: "scenario", kind: "scenario", label: "干预政策", technical: "分配制度组合", unit: "情景", status: "teaching", source: prototype },
      { key: "free-world", kind: "reference", label: "未干预世界怎样得到", technical: "无政策参照口径", value: "同一起点、不实施任何政策的模拟结果；A 无政策情景与未干预完全一致", unit: "口径", status: "teaching", source: prototype },
      ...classroomParameters,
      { key: "deduction", kind: "reference", label: "捐赠后怎样计算所得税", technical: "公益捐赠税前扣除", value: "先从计税收入中扣除捐赠，第一版无额外上限", unit: "规则", status: "confirmed", source: "教师确认记录（模型规格）" },
      { key: "donation-calibration", kind: "reference", label: "实际受益对象和逐户捐款标准", technical: "受益方、转付路径与捐赠基数校准", unit: "待老师提供", status: "pending" },
    ],
  },
  {
    id: "consumption", title: "家庭消费与储蓄", description: "说明家庭收入有多少用于日常支出，有多少存下来。",
    items: [
      { key: "consume", kind: "reference", label: "家庭会花掉多少收入", technical: "消费率与消费函数", unit: "%", status: "pending" },
      { key: "save", kind: "reference", label: "家庭会存下多少收入", technical: "家庭储蓄率", unit: "%", status: "pending" },
    ],
  },
];

export const SCENARIO_OPTIONS_LABEL = SCENARIOS.map(item => item.code + " " + item.label).join("／");
