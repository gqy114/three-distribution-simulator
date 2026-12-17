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

// 计数只比较用户输入与初始值，并用后端能力声明判断修改是否进入了当前结果。
export function countModifiedParameters(
  classroom: ClassroomSettings,
  taxBrackets: readonly TaxBracket[],
  capabilities: ParameterCapabilities,
): ModifiedParameterCounts {
  const keys: string[] = [];
  for (const key of Object.keys(CLASSROOM_DEFAULTS) as (keyof ClassroomSettings)[]) {
    if (classroom[key] !== CLASSROOM_DEFAULTS[key]) keys.push(key);
  }

  taxBrackets.forEach((bracket, index) => {
    const initial = DEFAULT_TAX_BRACKETS[index];
    if (!initial) return;
    if (bracket.rate !== initial.rate) keys.push(taxRateCapabilityKey(index));
    if (index < TAX_BRACKET_COUNT - 1 && bracket.upTo !== initial.upTo) {
      keys.push(taxLimitCapabilityKey(index));
    }
  });

  const effective = keys.filter(key => isParameterWired(key, capabilities)).length;
  return {
    effective,
    unwired: keys.length - effective,
    keys,
  };
}
