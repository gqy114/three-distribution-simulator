import type { GroupFrame, YearFrame } from "../data";

export function wealthLabel(frame: YearFrame) {
  return frame.wealthBasis === "net_wealth" ? "净财富" : "总资产";
}

export function populationPercent(group: GroupFrame) {
  if (!group.populationShareAvailable || !Number.isFinite(group.populationShare)) return "人口统计不可用";
  return ((group.populationShare as number) * 100).toFixed(2) + "%";
}

// 后端明确声明净财富口径时，金额字段必须与 wealthShare 使用同一口径。
export function amountWan(group: { assets?: number; netWealthWan?: number | null }, frame: YearFrame) {
  if (frame.wealthBasis === "net_wealth") {
    if (typeof group.netWealthWan !== "number" || !Number.isFinite(group.netWealthWan)) throw new Error("净财富金额不可用");
    return group.netWealthWan;
  }
  if (typeof group.assets !== "number" || !Number.isFinite(group.assets)) throw new Error("总资产不可用");
  return group.assets;
}
export function totalWan(frame: YearFrame) {
  if (frame.wealthBasis === "net_wealth") {
    if (typeof frame.totalNetWealthWan !== "number" || !Number.isFinite(frame.totalNetWealthWan)) throw new Error("净财富总量不可用");
    return frame.totalNetWealthWan;
  }
  if (typeof frame.totalAssets !== "number" || !Number.isFinite(frame.totalAssets)) throw new Error("总资产不可用");
  return frame.totalAssets;
}
