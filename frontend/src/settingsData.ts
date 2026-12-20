import { CLASSROOM_DEFAULTS, LAST_YEAR, SCENARIOS } from "./data";
import { DEFAULT_TAX_BRACKETS, TAX_THRESHOLD_UNIT, rateToPercent } from "./domain/taxBrackets";

type NumericClassroomKey = "strength" | "amount" | "intervention";
type Status = "confirmed" | "teaching" | "pending";
type ParameterBase = {
  key: string;
  label: string;
  technical: string;
  unit: string;
  status: Status;
  source?: string;
};
type Parameter = ParameterBase & (
  | { kind: "number"; value: number; min: number; max: number; step: number; classroomKey?: NumericClassroomKey }
  | { kind: "taxRate"; value: number; min: number; max: number; step: number; bracket: number }
  | { kind: "taxLimit"; value?: number; min: number; max: number; step: number; bracket: number }
  | { kind: "scenario"; value?: never }
  | { kind: "reference"; value?: string }
);

export const CLASSROOM_FIELDS = {
  strength: { label: "慈善捐赠力度", min: 0, max: 2, step: 0.1, unit: "倍", help: "课堂滑块范围为 0～2 倍，1 倍为基准；后端直接接收倍数。模型最终取值仍待老师确认。" },
  amount: { label: "基准捐赠金额", min: 0, max: 100000, step: 100, unit: "元", help: "用于估算高收入家庭捐赠的金额参考值。" },
  intervention: { label: "政策实施年份", min: 0, max: LAST_YEAR, step: 1, unit: "年", help: "从选定年份起实施，影响最早出现在下一年末。" },
} as const;

const teacher = "2026-12-09 教师确认记录（参数清单）";
const prototype = "现行课堂原型设定，适用范围限于本次教学模拟";

const classroomParameters: Parameter[] = (Object.keys(CLASSROOM_FIELDS) as NumericClassroomKey[]).map(key => ({
  ...CLASSROOM_FIELDS[key],
  key, classroomKey: key, kind: "number", value: CLASSROOM_DEFAULTS[key], status: "teaching", source: prototype,
  technical: { strength: "捐赠强度系数 λ（课堂以倍数显示）", amount: "基准捐赠绝对额", intervention: "政策实施起始年份（按仿真年份）" }[key],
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
      ...DEFAULT_TAX_BRACKETS.flatMap((bracket, index): Parameter[] => {
        const rate: Parameter = {
          key: "tax" + index,
          kind: "taxRate",
          bracket: index,
          label: "第 " + (index + 1) + " 档税率",
          technical: "第 " + (index + 1) + " 档边际税率，界面按百分数输入",
          value: rateToPercent(bracket.rate),
          min: 0,
          max: 100,
          step: 0.1,
          unit: "%",
          status: "confirmed",
          source: teacher,
        };
        if (index === DEFAULT_TAX_BRACKETS.length - 1) return [rate];
        return [
          rate,
          {
            key: "tax" + index + "Limit",
            kind: "taxLimit",
            bracket: index,
            label: "第 " + (index + 1) + " 档累计收入上限",
            technical: "本档应税收入上限（门槛），留空表示尚待提供",
            value: undefined,
            min: 0,
            max: Number.MAX_SAFE_INTEGER,
            step: 0.01,
            unit: TAX_THRESHOLD_UNIT,
            status: "pending",
            source: "尚无确认依据",
          },
        ];
      }),
      {
        key: "tax4Limit",
        kind: "reference",
        label: "第五档收入上限",
        technical: "最后一档不设上限",
        value: "无上限",
        unit: "上限",
        status: "confirmed",
        source: "本次税率接口规格：最后一档上限为空",
      },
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
      { key: "baseline-scenario", kind: "reference", label: "基准情景怎样得到", technical: "政策干预前规则口径", value: "维持干预前规则、政策始终不调整的路径；正式结果由后端模型提供", unit: "口径", status: "teaching", source: prototype },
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
