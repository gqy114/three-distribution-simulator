import { GROUPS } from "../data";
import type { ConductionFields, WorldFrames, YearFrame } from "../data";
import type { SimulationDataset } from "./dataCapabilities";
import { FRONTEND_FALLBACK_PARAMETER_CAPABILITIES, readParameterCapabilities } from "./parameterCapabilities";
import { FRAME_COUNT, isAffected } from "./timeline";

const FRAME_FIELDS = ["totalAssets", "totalHouseholds"] as const;
const GROUP_FIELDS = ["assets", "wealthShare", "households", "householdShare"] as const;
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

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function hasNumbers<K extends string>(value: unknown, fields: readonly K[]): value is Record<K, number> & Record<string, unknown> {
  return isRecord(value) && fields.every(field => typeof value[field] === "number" && Number.isFinite(value[field]));
}

function validateUnits(payload: Record<string, unknown>) {
  if (!isRecord(payload.units)) throw new Error("缺少 units 单位声明");
  if (payload.units.money !== "wan-yuan") throw new Error("金额单位必须声明为 wan-yuan（万元）");
  if (payload.units.shares !== "ratio") throw new Error("占比单位必须声明为 ratio（0～1 小数）");
  if (payload.units.taxRates !== "ratio") throw new Error("税率单位必须声明为 ratio（0～1 小数）");
  if (payload.units.households !== "household") throw new Error("户数单位必须声明为 household（户）");
}

function readOptionalNumber(
  entry: Record<string, unknown>,
  field: (typeof CONDUCTION_FIELDS)[number],
  context: string,
) {
  const value = entry[field];
  if (value === undefined) return undefined;
  if (value === null) return null;
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(context + "的 " + field + " 只能是有限数值或 null");
  }
  if (field === "effectiveTaxRate" && (value < 0 || value > 1)) {
    throw new Error(context + "的 effectiveTaxRate 必须使用 0～1 比率");
  }
  return value;
}

function readSeries(value: unknown, name: string): YearFrame[] {
  if (!Array.isArray(value) || value.length !== FRAME_COUNT) {
    throw new Error(name + "应提供 51 个快照（第 0 至 50 年）");
  }
  return Array.from(value, (frame: unknown, year) => {
    if (!hasNumbers(frame, FRAME_FIELDS) || frame.year !== year || !Array.isArray(frame.groups) || frame.groups.length !== GROUPS.length) {
      throw new Error(name + "第 " + year + " 年快照格式无效");
    }
    const entries: unknown[] = frame.groups;
    const groups = GROUPS.map((group, index) => {
      const entry: unknown = entries[index];
      if (!hasNumbers(entry, GROUP_FIELDS) || entry.code !== group.code) {
        throw new Error(name + "第 " + year + " 年第 " + group.code + " 组数据无效");
      }
      const context = name + "第 " + year + " 年第 " + group.code + " 组";
      const { assets, wealthShare, households, householdShare } = entry;
      return {
        ...group,
        assets,
        wealthShare,
        households,
        householdShare,
        effectiveTaxRate: readOptionalNumber(entry, "effectiveTaxRate", context),
        taxableIncome: readOptionalNumber(entry, "taxableIncome", context),
        taxPaid: readOptionalNumber(entry, "taxPaid", context),
        socialSecurityFund: readOptionalNumber(entry, "socialSecurityFund", context),
        socialSecurityIncome: readOptionalNumber(entry, "socialSecurityIncome", context),
        socialSecurityUse: readOptionalNumber(entry, "socialSecurityUse", context),
        savings: readOptionalNumber(entry, "savings", context),
        propertyIncome: readOptionalNumber(entry, "propertyIncome", context),
      };
    });
    return { year, totalAssets: frame.totalAssets, totalHouseholds: frame.totalHouseholds, groups };
  });
}

function sameSnapshot(left: YearFrame, right: YearFrame) {
  return FRAME_FIELDS.every(field => left[field] === right[field])
    && left.groups.every((group, index) =>
      GROUP_FIELDS.every(field => group[field] === right.groups[index][field])
      && CONDUCTION_FIELDS.every(field => (group[field] ?? null) === (right.groups[index][field] ?? null)));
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
