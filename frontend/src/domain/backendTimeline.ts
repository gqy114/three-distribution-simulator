import { GROUPS } from "../data";
import type { BackendMetric, ConductionFields, GroupFrame, WorldFrames, YearFrame } from "../data";
import type { SimulationDataset } from "./dataCapabilities";
import { readParameterCapabilities } from "./parameterCapabilities";
import { FRAME_COUNT, isAffected } from "./timeline";

const CONDUCTION_FIELDS = [
  "effectiveTaxRate",
  "taxableIncome",
  "taxPaid",
  "socialSecurityFund",
  "socialSecurityIncome",
  "socialSecurityUse",
  "savings",
  "propertyIncome",
] as const satisfies readonly (keyof ConductionFields)[];

const CONDUCTION_UNITS: Record<keyof ConductionFields, string> = {
  effectiveTaxRate: "ratio",
  taxableIncome: "CNY/year",
  taxPaid: "CNY/year",
  socialSecurityFund: "CNY/year",
  socialSecurityIncome: "CNY/year",
  socialSecurityUse: "CNY/year",
  savings: "CNY",
  propertyIncome: "CNY/year",
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function finite(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function requireNumber(value: unknown, context: string): number {
  if (!finite(value)) throw new Error(context + " 必须是有限数值");
  return value;
}

function optionalNumber(value: unknown, context: string): number | null | undefined {
  if (value === undefined) return undefined;
  if (value === null) return null;
  if (!finite(value)) throw new Error(context + " 只能是有限数值或 null");
  return value;
}

function requireBoolean(value: unknown, context: string): boolean {
  if (typeof value !== "boolean") throw new Error(context + " 必须是布尔值");
  return value;
}

function validateUnits(payload: Record<string, unknown>) {
  if (!isRecord(payload.units)) throw new Error("缺少 units 单位声明");
  if (payload.units.money !== "wan-yuan") throw new Error("金额单位必须声明为 wan-yuan（万元）");
  if (payload.units.shares !== "ratio") throw new Error("占比单位必须声明为 ratio（0～1 小数）");
  if (payload.units.taxRates !== "ratio") throw new Error("税率单位必须声明为 ratio（0～1 小数）");
  if (payload.units.households !== "household") throw new Error("户数单位必须声明为 household（户）");
}

/**
 * 读取一个后端指标字段。
 * 后端以 Metric 对象输出（value/unit/available/reason）；金额统一换算为万元，不可用时返回 null。
 * 旧版纯数字夹具仍按前端单位读取，便于对比历史快照。
 */
function readMetricField(
  entry: Record<string, unknown>,
  field: keyof ConductionFields,
  context: string,
): { numeric: number | null | undefined; metric?: BackendMetric } {
  const value = entry[field];
  if (value === undefined) return { numeric: undefined };
  if (value === null) return { numeric: null };
  if (isRecord(value)) {
    if (typeof value.available !== "boolean") throw new Error(context + " 的 " + field + " 缺少 available 声明");
    if (typeof value.unit !== "string" || !value.unit) throw new Error(context + " 的 " + field + " 缺少 unit 声明");
    const expectedUnit = CONDUCTION_UNITS[field];
    if (value.unit !== expectedUnit) {
      throw new Error(context + " 的 " + field + " 单位必须是 " + expectedUnit);
    }
    const reason = value.reason === undefined ? null : value.reason;
    if (reason !== null && typeof reason !== "string") throw new Error(context + " 的 " + field + " reason 必须是字符串或 null");
    if (!value.available) {
      if (value.value !== null) throw new Error(context + " 的 " + field + " 不可用时必须为 null");
      return { numeric: null, metric: { value: null, unit: value.unit, available: false, reason } };
    }
    if (!finite(value.value)) throw new Error(context + " 的 " + field + " 可用值必须是有限数值");
    const numeric = value.unit === "ratio" ? value.value : value.value / 10000;
    return { numeric, metric: { value: value.value, unit: value.unit, available: true, reason } };
  }
  if (finite(value)) return { numeric: value };
  throw new Error(context + " 的 " + field + " 只能是后端指标对象、有限数值或 null");
}

function readGroup(
  entry: unknown,
  index: number,
  name: string,
  year: number,
  wealthBasis: "gross_assets" | "net_wealth",
): GroupFrame {
  const group = GROUPS[index];
  const context = name + "第 " + year + " 年第 " + group.code + " 组";
  if (!isRecord(entry)) throw new Error(context + " 数据无效");
  if (entry.code !== group.code) throw new Error(context + " 代码不匹配");
  if (entry.assetsBasis !== undefined && entry.assetsBasis !== "gross_assets") {
    throw new Error(context + " 的 assetsBasis 只支持 gross_assets");
  }
  const metrics: Record<string, BackendMetric> = {};
  const conduction: ConductionFields = {};
  for (const field of CONDUCTION_FIELDS) {
    const { numeric, metric } = readMetricField(entry, field, context);
    if (metric) metrics[field] = metric;
    if (numeric !== undefined) conduction[field] = numeric;
  }
  const wealthShare = optionalNumber(entry.wealthShare, context + " 的 wealthShare");
  if (wealthShare === undefined) throw new Error(context + " 缺少 wealthShare");
  if (wealthShare === null) {
    throw new Error(context + " 的净财富占比不可用（后端声明财富结构不适合可视化），不以 0 代替");
  }
  const netWealthWan = wealthBasis === "net_wealth"
    ? requireNumber(entry.netWealthWan, context + " 的 netWealthWan")
    : optionalNumber(entry.netWealthWan, context + " 的 netWealthWan") ?? null;
  return {
    ...group,
    assets: requireNumber(entry.assets, context + " 的 assets"),
    wealthShare,
    households: requireNumber(entry.households, context + " 的 households"),
    householdShare: requireNumber(entry.householdShare, context + " 的 householdShare"),
    netWealthWan,
    population: optionalNumber(entry.population, context + " 的 population") ?? null,
    populationShare: optionalNumber(entry.populationShare, context + " 的 populationShare") ?? null,
    populationAvailable: entry.populationAvailable === undefined
      ? false
      : requireBoolean(entry.populationAvailable, context + " 的 populationAvailable"),
    populationShareAvailable: entry.populationShareAvailable === undefined
      ? false
      : requireBoolean(entry.populationShareAvailable, context + " 的 populationShareAvailable"),
    ...conduction,
    metrics,
  };
}

function readSeries(value: unknown, name: string): YearFrame[] {
  if (!Array.isArray(value) || value.length !== FRAME_COUNT) {
    throw new Error(name + "应提供 51 个快照（第 0 至 50 年）");
  }
  return value.map((frame: unknown, year) => {
    if (!isRecord(frame) || frame.year !== year || !Array.isArray(frame.groups) || frame.groups.length !== GROUPS.length) {
      throw new Error(name + "第 " + year + " 年快照格式无效");
    }
    if (frame.wealthBasis !== undefined && frame.wealthBasis !== "net_wealth") {
      throw new Error(name + "第 " + year + " 年的财富口径只支持 net_wealth");
    }
    const wealthBasis = frame.wealthBasis === "net_wealth" ? "net_wealth" : "gross_assets";
    return {
      year,
      totalAssets: requireNumber(frame.totalAssets, name + "第 " + year + " 年的 totalAssets"),
      totalHouseholds: requireNumber(frame.totalHouseholds, name + "第 " + year + " 年的 totalHouseholds"),
      totalNetWealthWan: wealthBasis === "net_wealth"
        ? requireNumber(frame.totalNetWealthWan, name + "第 " + year + " 年的 totalNetWealthWan")
        : optionalNumber(frame.totalNetWealthWan, name + "第 " + year + " 年的 totalNetWealthWan") ?? null,
      wealthBasis,
      groups: (frame.groups as unknown[]).map((entry, index) => readGroup(entry, index, name, year, wealthBasis)),
    };
  });
}

function sameGroup(left: GroupFrame, right: GroupFrame) {
  const basics = ["assets", "wealthShare", "households", "householdShare", "netWealthWan", "population", "populationShare"] as const;
  if (!basics.every(field => (left[field] ?? null) === (right[field] ?? null))) return false;
  return CONDUCTION_FIELDS.every(field => (left[field] ?? null) === (right[field] ?? null));
}

function sameSnapshot(left: YearFrame, right: YearFrame) {
  return left.year === right.year
    && left.wealthBasis === right.wealthBasis
    && left.totalAssets === right.totalAssets
    && left.totalHouseholds === right.totalHouseholds
    && (left.totalNetWealthWan ?? null) === (right.totalNetWealthWan ?? null)
    && left.groups.every((group, index) => sameGroup(group, right.groups[index]));
}

// 接收服务端汇总后的 UI 数据。校验失败只抛出错误，不在生产课堂模式静默回退演示曲线。
export function adaptBackendTimeline(payload: unknown, policyYear: number | null, _fallback?: () => WorldFrames, _development = import.meta.env.DEV): SimulationDataset {
  try {
    if (!isRecord(payload)) throw new Error("缺少情景序列");
    validateUnits(payload);
    const parameterCapabilities = readParameterCapabilities(payload);
    const baseline = readSeries(payload.baseline, "基准情景");
    const intervention = readSeries(payload.intervention, "政策干预情景");
    if (!sameSnapshot(intervention[0], baseline[0])) throw new Error("两条情景的第 0 年快照必须完全一致");
    for (const frame of intervention) {
      if ((policyYear === null || !isAffected(frame.year, policyYear)) && !sameSnapshot(frame, baseline[frame.year])) {
        throw new Error("第 " + frame.year + " 年仍应与基准情景一致");
      }
    }
    return {
      frames: { baseline, intervention },
      source: "backend",
      parameterCapabilities,
    };
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    const message = "仿真序列校验失败：" + detail;
    throw new Error(message, { cause: error });
  }
}

