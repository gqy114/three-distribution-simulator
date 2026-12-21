import { CLASSROOM_DEFAULTS } from "../data";
import type { ClassroomSettings } from "../data";
import {
  TAX_BRACKET_COUNT,
  validateTaxBrackets,
  WAN_YUAN_TO_YUAN,
} from "./taxBrackets";
import type { SimulationInput, TaxBracket } from "./taxBrackets";

export const B2_PRESET_ID = "classroom_b2_candidate";
export const B2_PRESET_VERSION = "5.4A-1";
export const B2_PRESET_STATUS = "candidate";
export const B2_PRESET_YEARS = 50;

export interface B2PresetBaseline {
  rates: number[];
  thresholds: number[];
  intensity: number;
  medical_standard: number;
}

export interface B2PresetMetadata {
  presetId: string;
  presetVersion: string;
  displayName: string;
  status: string;
  teacherConfirmed: boolean;
  synthetic: boolean;
  sampleCount: number;
  householdCount?: number;
  populationCount?: number;
  sampleHash?: string;
}

export interface B2Preset extends B2PresetMetadata {
  baseline: B2PresetBaseline;
}

export type B2PresetErrorCode =
  | "catalog_missing"
  | "catalog_entry_missing"
  | "catalog_metadata_missing"
  | "preset_version_mismatch"
  | "catalog_baseline_missing"
  | "preset_changed";

export class B2PresetError extends Error {
  readonly code: B2PresetErrorCode;
  readonly metadata: B2PresetMetadata | null;

  constructor(code: B2PresetErrorCode, message: string, metadata: B2PresetMetadata | null = null) {
    super(message);
    this.name = "B2PresetError";
    this.code = code;
    this.metadata = metadata;
  }
}

export interface B2Draft {
  preset: B2Preset;
  classroom: ClassroomSettings;
  taxBrackets: TaxBracket[];
  medicalStandard: number;
}

export interface PresetPolicyOverrides {
  rates?: number[];
  thresholds?: number[];
  medical_standard?: number;
  intensity?: number;
}

export interface PresetComparisonRequest {
  preset_id: string;
  preset_version: string;
  years: 50;
  intervention_year: number;
  policy: PresetPolicyOverrides;
  output_level: "summary";
  cache: true;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function finite(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function requiredString(record: Record<string, unknown>, field: string, context: string) {
  const value = record[field];
  if (typeof value !== "string" || value.length === 0) {
    throw new Error(context + " 缺少非空字符串 " + field);
  }
  return value;
}

function requiredBoolean(record: Record<string, unknown>, field: string, context: string) {
  const value = record[field];
  if (typeof value !== "boolean") {
    throw new Error(context + " 缺少布尔值 " + field);
  }
  return value;
}

function requiredSampleCount(record: Record<string, unknown>, context: string) {
  const value = record.sample_count;
  if (!Number.isInteger(value) || (value as number) <= 0) {
    throw new Error(context + " 缺少正整数 sample_count");
  }
  return value as number;
}

function readMetadata(item: Record<string, unknown>): B2PresetMetadata {
  const context = "B2 预设目录条目";
  try {
    const sampleCount = requiredSampleCount(item, context);
    if (item.household_count !== undefined && item.household_count !== sampleCount) {
      throw new Error("家庭样本数与家庭户数不一致");
    }
    if (item.population_count !== undefined && (!Number.isSafeInteger(item.population_count) || Number(item.population_count) < 0)) {
      throw new Error("总人口必须为非负整数");
    }
    return {
      presetId: requiredString(item, "preset_id", context),
      presetVersion: requiredString(item, "preset_version", context),
      displayName: requiredString(item, "display_name", context),
      status: requiredString(item, "status", context),
      teacherConfirmed: requiredBoolean(item, "teacher_confirmed", context),
      synthetic: requiredBoolean(item, "synthetic", context),
      sampleCount,
      householdCount: finite(item.household_count) && item.household_count >= 0 ? item.household_count : undefined,
      populationCount: finite(item.population_count) && item.population_count >= 0 ? item.population_count : undefined,
      sampleHash: typeof item.sample_hash === "string" ? item.sample_hash : undefined,
    };
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    throw new B2PresetError(
      "catalog_metadata_missing",
      "预设目录字段缺失（" + detail + "），请更新含 5.4B 的后端后重新选择工程模式。",
    );
  }
}

function readRates(value: unknown, context: string) {
  if (!Array.isArray(value) || value.length !== TAX_BRACKET_COUNT
    || !value.every(rate => finite(rate) && rate >= 0 && rate <= 1)) {
    throw new Error(context + " rates 必须是五项 0～1 小数");
  }
  for (let index = 1; index < value.length; index++) {
    if (value[index] <= value[index - 1]) {
      throw new Error(context + " rates 必须严格递增");
    }
  }
  return [...value] as number[];
}

function readThresholds(value: unknown, context: string) {
  if (!Array.isArray(value) || value.length !== TAX_BRACKET_COUNT - 1
    || !value.every(threshold => finite(threshold) && threshold > 0)) {
    throw new Error(context + " thresholds 必须是四项正值首年金额（元）");
  }
  for (let index = 1; index < value.length; index++) {
    if (value[index] <= value[index - 1]) {
      throw new Error(context + " thresholds 必须严格递增");
    }
  }
  return [...value] as number[];
}

function readNonNegative(value: unknown, field: string, context: string) {
  if (!finite(value) || value < 0) throw new Error(context + " 缺少非负数值 " + field);
  return value;
}

function readBaseline(value: unknown, metadata: B2PresetMetadata): B2PresetBaseline {
  const context = "B2 预设 baseline";
  if (!isRecord(value)) {
    throw new B2PresetError(
      "catalog_baseline_missing",
      "预设目录缺少工程基准 baseline，请更新含 5.4B 的后端后重新选择工程模式。",
      metadata,
    );
  }
  try {
    return {
      rates: readRates(value.rates, context),
      thresholds: readThresholds(value.thresholds, context),
      intensity: readNonNegative(value.intensity, "intensity", context),
      medical_standard: readNonNegative(value.medical_standard, "medical_standard", context),
    };
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    throw new B2PresetError(
      "catalog_baseline_missing",
      "预设目录 baseline 不完整（" + detail + "），请更新含 5.4B 的后端后重新选择工程模式。",
      metadata,
    );
  }
}

export function readB2Preset(payload: unknown): B2Preset {
  if (!Array.isArray(payload)) {
    throw new B2PresetError(
      "catalog_missing",
      "预设目录缺失或不是数组，请更新含 5.4B 的服务后重新选择工程模式。",
    );
  }
  const item = payload.find(entry => isRecord(entry) && entry.preset_id === B2_PRESET_ID);
  if (!isRecord(item)) {
    throw new B2PresetError(
      "catalog_entry_missing",
      "预设目录没有 " + B2_PRESET_ID + "，请更新含 5.4B 的服务后重新选择工程模式。",
    );
  }
  const metadata = readMetadata(item);
  if (metadata.presetVersion !== B2_PRESET_VERSION
    || metadata.status !== B2_PRESET_STATUS
    || metadata.teacherConfirmed !== false) {
    throw new B2PresetError(
      "preset_version_mismatch",
      "B2 预设版本、候选状态或教师确认状态不符合当前前端要求，请更新前端与含 5.4B 的服务后重新选择工程模式。",
      metadata,
    );
  }
  return { ...metadata, baseline: readBaseline(item.baseline, metadata) };
}

function sameNumber(left: number, right: number) {
  const scale = Math.max(1, Math.abs(left), Math.abs(right));
  return Math.abs(left - right) <= 1e-9 * scale;
}

function sameNumbers(left: readonly number[], right: readonly number[]) {
  return left.length === right.length && left.every((value, index) => sameNumber(value, right[index]));
}

export function sameB2Baseline(left: B2PresetBaseline, right: B2PresetBaseline) {
  return sameNumbers(left.rates, right.rates)
    && sameNumbers(left.thresholds, right.thresholds)
    && sameNumber(left.intensity, right.intensity)
    && sameNumber(left.medical_standard, right.medical_standard);
}

export function buildPresetComparisonRequest(
  input: SimulationInput,
  preset: B2Preset,
  medicalStandard: number,
): PresetComparisonRequest {
  if (preset.presetId !== B2_PRESET_ID || preset.presetVersion !== B2_PRESET_VERSION) {
    throw new Error("B2 预设标识或版本无效");
  }
  const interventionYear = Math.trunc(input.classroom.intervention);
  if (!Number.isFinite(input.classroom.intervention)
    || input.classroom.intervention !== interventionYear
    || interventionYear < 0
    || interventionYear > B2_PRESET_YEARS) {
    throw new Error("政策实施年份必须是 0 至 " + B2_PRESET_YEARS + " 的整数");
  }
  if (!finite(medicalStandard) || medicalStandard < 0) {
    throw new Error("医保支持标准必须是非负有限数值");
  }
  const strength = input.classroom.strength;
  if (!finite(strength) || strength < 0 || strength > 2) {
    throw new Error("慈善捐赠力度必须在 0 至 2 倍之间");
  }

  const issues = validateTaxBrackets(input.taxBrackets, preset.baseline.rates, "目录基准");
  const blocking = issues.find(issue => issue.severity === "error");
  if (blocking) throw new Error(blocking.message);
  const rates = input.taxBrackets.map(bracket => bracket.rate);
  const thresholds = input.taxBrackets.slice(0, TAX_BRACKET_COUNT - 1).map(bracket => bracket.upTo);
  if (!thresholds.every((value): value is number => finite(value) && value > 0)) {
    throw new Error("B2 工程预设必须提供四项完整且严格递增的首年收入门槛（元）");
  }

  const policy: PresetPolicyOverrides = {};
  if (input.classroom.scenario !== "baseline") {
    if (!sameNumbers(rates, preset.baseline.rates)) policy.rates = [...rates];
    if (!sameNumbers(thresholds, preset.baseline.thresholds)) policy.thresholds = [...thresholds];
    if (!sameNumber(medicalStandard, preset.baseline.medical_standard)) {
      policy.medical_standard = medicalStandard;
    }
    if (input.classroom.scenario === "donation"
      && !sameNumber(strength, preset.baseline.intensity)) {
      policy.intensity = strength;
    }
  }

  return {
    preset_id: preset.presetId,
    preset_version: preset.presetVersion,
    years: B2_PRESET_YEARS,
    intervention_year: interventionYear,
    policy,
    output_level: "summary",
    cache: true,
  };
}

export function createB2Draft(preset: B2Preset): B2Draft {
  const thresholdsWan = preset.baseline.thresholds.map(value => value / WAN_YUAN_TO_YUAN);
  return {
    preset,
    classroom: {
      scenario: "baseline",
      strength: preset.baseline.intensity,
      amount: 0,
      intervention: CLASSROOM_DEFAULTS.intervention,
    },
    taxBrackets: preset.baseline.rates.map((rate, index) => ({
      rate,
      upTo: index === TAX_BRACKET_COUNT - 1 ? null : thresholdsWan[index],
    })),
    medicalStandard: preset.baseline.medical_standard,
  };
}
