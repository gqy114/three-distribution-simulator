import { totalWan } from "./wealth";
import type { FundingSeries, WorldFrames, YearFrame } from "../data";
import type { ParameterCapabilities } from "./parameterCapabilities";

export type DataSource = "demo" | "backend" | "unavailable";

export const DATA_SOURCE_LABELS: Readonly<Record<DataSource, string>> = {
  demo: "演示数据",
  backend: "后端模型 · 已加载",
  unavailable: "数据不可用",
};

export const DATA_SOURCE_DESCRIPTIONS: Readonly<Record<DataSource, string>> = {
  demo: "当前图表来自离线教学演示曲线，用于展示课堂交互，不代表现实统计或完整模型结果。",
  backend: "当前图表来自后端模型返回的年度汇总结果。",
  unavailable: "正式课堂模式无法取得有效后端数据，本次政策效果和实验结论已停止生成。",
};

export const DEMO_POPULATION_DESCRIPTION =
  "演示数据的人口字段按每户 2.8 人模拟生成，只用于验证纺锤图渲染，不代表真实家庭规模或现实统计。";

export interface SimulationDataset {
  frames: WorldFrames | null;
  source: DataSource;
  parameterCapabilities: ParameterCapabilities;
  funding?: FundingSeries;
  outputLevel?: "summary" | "full";
}

export interface DataCapabilityConfig {
  /** 总资产差异达到参考总资产的百万分之一时，视为总量会随政策变化。 */
  totalAssetsRelativeTolerance: number;
  /** 占比差显示到 0.1 个百分点，差的绝对值小于 0.05 个百分点时显示“无差异”。 */
  shareDisplayStep: number;
  /** 金额差显示到 1 万元，差的绝对值小于 0.5 万元时显示“无差异”。 */
  totalAssetsDisplayStep: number;
}

export const DATA_CAPABILITY_CONFIG: Readonly<DataCapabilityConfig> = {
  totalAssetsRelativeTolerance: 1e-6,
  shareDisplayStep: 0.1,
  totalAssetsDisplayStep: 1,
};

export interface DataCapabilities {
  totalAssetsVaries: boolean;
  maxTotalAssetsDifference: number;
  referenceTotalAssets: number;
  relativeTotalAssetsDifference: number;
}

export interface QuantizedDifference {
  raw: number;
  direction: -1 | 0 | 1;
  magnitude: number;
  /**
   * 原始差值非零、但小于界面最小显示单位的一半。
   * 此时不能写成“无差异”，应显示“增加/减少不足一个显示单位”。
   */
  belowResolution: boolean;
  /** 原始差值的正负方向；保留给精度不足时的中性文案使用。 */
  rawDirection: -1 | 0 | 1;
}

// 阈值严格按“大于等于有效、小于无效”判断，避免边界上的浮点误差改变结论。
export function isTotalAssetsDifferenceSignificant(
  maxDifference: number,
  referenceTotalAssets: number,
  config: DataCapabilityConfig = DATA_CAPABILITY_CONFIG,
) {
  const threshold = referenceTotalAssets * config.totalAssetsRelativeTolerance;
  return maxDifference > 0 && maxDifference >= threshold;
}

// 对同一数据源内的全部情景两两比较，只读取结果字段，不重新计算任何经济模型。
export function detectDataCapabilities(
  series: readonly (readonly YearFrame[])[],
  config: DataCapabilityConfig = DATA_CAPABILITY_CONFIG,
): DataCapabilities {
  if (series.length === 0) {
    throw new Error("数据能力检测至少需要一组情景序列");
  }

  let referenceTotalAssets = 0;
  for (const world of series) {
    for (const frame of world) {
      referenceTotalAssets = Math.max(referenceTotalAssets, Math.abs(totalWan(frame)));
    }
  }

  let maxTotalAssetsDifference = 0;
  for (let left = 0; left < series.length; left++) {
    for (let right = left + 1; right < series.length; right++) {
      const frameCount = Math.min(series[left].length, series[right].length);
      for (let year = 0; year < frameCount; year++) {
        const difference = Math.abs(totalWan(series[left][year]) - totalWan(series[right][year]));
        maxTotalAssetsDifference = Math.max(maxTotalAssetsDifference, difference);
      }
    }
  }

  return {
    totalAssetsVaries: isTotalAssetsDifferenceSignificant(maxTotalAssetsDifference, referenceTotalAssets, config),
    maxTotalAssetsDifference,
    referenceTotalAssets,
    relativeTotalAssetsDifference: referenceTotalAssets > 0 ? maxTotalAssetsDifference / referenceTotalAssets : 0,
  };
}

export function detectWorldCapabilities(
  worlds: WorldFrames,
  config: DataCapabilityConfig = DATA_CAPABILITY_CONFIG,
) {
  return detectDataCapabilities([worlds.intervention, worlds.baseline], config);
}

// 所有界面差异共用同一显示精度规则，第一步先确定是否达到半个最小显示单位。
export function quantizeDifference(
  current: number,
  reference: number,
  displayStep: number,
  forceNoDifference = false,
): QuantizedDifference {
  const raw = current - reference;
  const scaled = Math.abs(raw) / displayStep;
  const boundary = 0.5 - 1e-10;
  if (forceNoDifference || !Number.isFinite(raw)) {
    return { raw, direction: 0, magnitude: 0, belowResolution: false, rawDirection: 0 };
  }
  if (raw === 0) {
    return { raw, direction: 0, magnitude: 0, belowResolution: false, rawDirection: 0 };
  }
  const rawDirection = raw > 0 ? 1 : -1;
  if (scaled < boundary) {
    return { raw, direction: 0, magnitude: 0, belowResolution: true, rawDirection };
  }
  const steps = Math.max(1, Math.round(scaled));
  return {
    raw,
    direction: rawDirection,
    magnitude: Math.round(steps * displayStep * 1e9) / 1e9,
    belowResolution: false,
    rawDirection,
  };
}
