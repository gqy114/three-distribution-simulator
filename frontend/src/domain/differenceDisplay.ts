import { DATA_CAPABILITY_CONFIG } from "./dataCapabilities";
import type { QuantizedDifference } from "./dataCapabilities";

export type DifferenceUnit = "百分点" | "万元";
export type DifferenceDisplayStyle = "arrows" | "signed" | "words";

function magnitudeText(magnitude: number, unit: DifferenceUnit) {
  return unit === "万元"
    ? Math.round(magnitude).toLocaleString("zh-CN") + " 万元"
    : magnitude.toFixed(1) + " 个百分点";
}

/**
 * 统一把已量化差值转成课堂文案：
 * 严格零差写作“无差异”；非零但显示不出的差值写“增加/减少不足一个单位”。
 */
export function differenceText(
  difference: QuantizedDifference,
  unit: DifferenceUnit,
  style: DifferenceDisplayStyle,
) {
  if (difference.belowResolution) {
    const threshold = unit === "万元"
      ? DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep
      : DATA_CAPABILITY_CONFIG.shareDisplayStep;
    const direction = difference.rawDirection > 0 ? "增加" : "减少";
    const displayUnit = unit === "万元" ? "万元" : "个百分点";
    return direction + "不足 " + threshold + " " + displayUnit;
  }
  if (difference.direction === 0) return "无差异";

  const magnitude = magnitudeText(difference.magnitude, unit);
  if (style === "words") return (difference.direction > 0 ? "高出 " : "低出 ") + magnitude;
  if (style === "signed") return (difference.direction > 0 ? "+" : "−") + magnitude;
  return (difference.direction > 0 ? "▲ " : "▼ ") + magnitude;
}
