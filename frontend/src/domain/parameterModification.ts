import { CLASSROOM_DEFAULTS } from "../data";
import type { ClassroomSettings } from "../data";
import { isParameterWired } from "./parameterCapabilities";
import type { ParameterCapabilities } from "./parameterCapabilities";
import {
  DEFAULT_TAX_BRACKETS,
  TAX_BRACKET_COUNT,
  taxLimitCapabilityKey,
  taxRateCapabilityKey,
} from "./taxBrackets";
import type { TaxBracket } from "./taxBrackets";

export interface ModifiedParameterCounts {
  effective: number;
  unwired: number;
  keys: readonly string[];
}

export interface ModificationBaseline {
  classroom: ClassroomSettings;
  taxBrackets: readonly TaxBracket[];
}

export interface MedicalStandardModification {
  current: number;
  baseline: number;
}

const LOCAL_BASELINE: ModificationBaseline = {
  classroom: CLASSROOM_DEFAULTS,
  taxBrackets: DEFAULT_TAX_BRACKETS,
};

function sameNumber(left: number, right: number) {
  const scale = Math.max(1, Math.abs(left), Math.abs(right));
  return Math.abs(left - right) <= 1e-9 * scale;
}

// 计数只比较用户输入与初始值，并用后端能力声明判断修改是否进入了当前结果。
export function countModifiedParameters(
  classroom: ClassroomSettings,
  taxBrackets: readonly TaxBracket[],
  capabilities: ParameterCapabilities,
  baseline: ModificationBaseline = LOCAL_BASELINE,
  medicalStandard?: MedicalStandardModification,
): ModifiedParameterCounts {
  const keys: string[] = [];
  for (const key of Object.keys(CLASSROOM_DEFAULTS) as (keyof ClassroomSettings)[]) {
    if (classroom[key] !== baseline.classroom[key]) keys.push(key);
  }

  taxBrackets.forEach((bracket, index) => {
    const initial = baseline.taxBrackets[index];
    if (!initial) return;
    if (!sameNumber(bracket.rate, initial.rate)) keys.push(taxRateCapabilityKey(index));
    const limitChanged = typeof bracket.upTo === "number" && typeof initial.upTo === "number"
      ? !sameNumber(bracket.upTo, initial.upTo)
      : bracket.upTo !== initial.upTo;
    if (index < TAX_BRACKET_COUNT - 1 && limitChanged) {
      keys.push(taxLimitCapabilityKey(index));
    }
  });
  if (medicalStandard && !sameNumber(medicalStandard.current, medicalStandard.baseline)) {
    keys.push("medical_standard");
  }

  const effective = keys.filter(key => isParameterWired(key, capabilities)).length;
  return {
    effective,
    unwired: keys.length - effective,
    keys,
  };
}
