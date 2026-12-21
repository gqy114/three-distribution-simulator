import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CLASSROOM_DEFAULTS, demoWorldFrames, hasVisualizableWealthShares, metricRawDifference, metricValue } from "../data";
import type { YearFrame } from "../data";
import { TrendChart } from "../TrendChart";
import { HouseholdChart, WealthChart } from "../DistributionCharts";
import { amountWan, populationPercent, totalWan, wealthLabel } from "./wealth";
import { isAffected, policyTimingHint } from "./timeline";
import { quantizeDifference } from "./dataCapabilities";
import { differenceText } from "./differenceDisplay";

const original = demoWorldFrames(CLASSROOM_DEFAULTS).baseline[0];
function net(values = [1000, 2000, 3000, 4000, 5000]): YearFrame {
  const total = values.reduce((sum, n) => sum + n, 0);
  return {
    ...original, wealthBasis: "net_wealth", totalAssets: 30000, totalNetWealthWan: total,
    wealthSharesVisualizable: total > 0, wealthSharesReason: total ? null : "总净财富为零",
    groups: original.groups.map((g, i) => ({
      ...g, assets: values[i] + 3000, netWealthWan: values[i],
      wealthShareAvailable: total > 0, wealthShare: total ? values[i] / total : null,
    })),
  };
}
const interaction = { active: null, pinned: null, onHover() {}, onPin() {} };
function props(f: YearFrame) {
  const series = Array.from({ length: 51 }, (_, year) => ({ ...f, year }));
  return { worlds: { baseline: series, intervention: series }, year: 0, layout: "side" as const,
    theme: "console" as const, progress: 0, interaction };
}
function trend(f: YearFrame, mode: "share" | "amount" = "amount") {
  return renderToStaticMarkup(<TrendChart {...props(f)} mode={mode} animateIntro={false} reducedMotion
    position={0} intervention={15} policyPath={null} pulse={false} playing={false} fontScale={1}
    onMode={() => {}} onYear={() => {}} />);
}

describe("课堂财富与人口口径", () => {
  it("趋势图使用净财富总量、组金额及对应无障碍描述", () => {
    const html = trend(net());
    expect(html).toContain("1.50");
    expect(html).toContain("1,000 万元");
    expect(html).toContain("五组净财富金额");
    expect(html).not.toContain("家庭总资产");
  });
  it("五组金额与总量、占比一致", () => {
    const f = net();
    expect(f.groups.reduce((sum, g) => sum + amountWan(g, f), 0)).toBe(totalWan(f));
    for (const g of f.groups) expect(g.wealthShare).toBe(amountWan(g, f) / totalWan(f));
    expect(trend(f, "share")).toContain("五组净财富占比");
    expect(trend(f, "share")).toContain("6.7%");
  });
  it("政策差按净额和百分点计算，资产不变也能观察差异", () => {
    const a = net(), b = net([1300, 2000, 3000, 4000, 4700]);
    expect(metricRawDifference(b, a, "lowWealth")).toBeCloseTo(2, 12);
    expect(metricRawDifference(net([900, 2000, 3000, 4000, 5000]), a, "totalAssets")).toBe(-100);
  });
  it("旧版总资产序列仍读取原金额", () => {
    const f = { ...net(), wealthBasis: "gross_assets" as const };
    expect(totalWan(f)).toBe(30000);
    expect(amountWan(f.groups[0], f)).toBe(4000);
    expect(wealthLabel(f)).toBe("总资产");
  });
  it("净额缺失拒绝回退", () => {
    expect(() => totalWan({ ...net(), totalNetWealthWan: null })).toThrow("不可用");
    expect(() => amountWan({ assets: 42 }, net())).toThrow("不可用");
  });
  it("零净财富保留金额和原因，无占比饼图", () => {
    const f = net([0, 0, 0, 0, 0]);
    expect(totalWan(f)).toBe(0);
    expect(metricValue(f, "lowWealth")).toBeNull();
    expect(trend(f, "share")).toContain("总净财富为零");
    const cake = renderToStaticMarkup(<WealthChart {...props(f)} />);
    expect(cake).toContain("当前财富占比不可用");
    expect(cake).not.toMatch(/<canvas|NaN|Infinity|undefined/);
  });
  it("负财富不截断、不画面积和饼图", () => {
    const f = net([-10, 20, 30, 40, 50]);
    expect(hasVisualizableWealthShares(f)).toBe(false);
    expect(trend(f)).toContain("序列含负财富");
    expect(amountWan(f.groups[0], f)).toBe(-10);
  });
  it("空组与合法零占比", () => {
    const f = net([0, 2, 3, 4, 5]);
    f.groups[0].households = 0;
    expect(metricValue(f, "lowWealth")).toBe(0);
    expect(renderToStaticMarkup(<WealthChart {...props(f)} />)).not.toMatch(/NaN|Infinity/);
  });
  it("户数、人口具有独立分母，缺人口与零人口分开", () => {
    const f = net(), g = f.groups[2];
    Object.assign(g, { population: 2323, households: 900, populationShare: 2323 / 7765, householdShare: .3 });
    expect(populationPercent(g)).toBe("29.92%");
    expect(metricValue(f, "midHouseholds")).toBe(.3);
    expect(metricValue(f, "midPopulation")).toBe(2323 / 7765);
    expect(populationPercent({ ...g, populationShare: 0 })).toBe("0.00%");
    g.populationShareAvailable = false;
    expect(metricValue(f, "midPopulation")).toBeNull();
    expect(renderToStaticMarkup(<HouseholdChart {...props(f)} />)).toContain("未以家庭户数替代");
  });
  it("微小差异和严格相同分别说明", () => {
    expect(differenceText(quantizeDifference(0.0001, 0, .1), "百分点", "words")).toContain("不足");
    expect(differenceText(quantizeDifference(0, 0, .1), "百分点", "words")).toBe("无差异");
  });
  it.each([0, 15, 49, 50])("第 %i 年末快照未受影响", year => {
    expect(isAffected(year, year)).toBe(false);
    if (year < 50) expect(isAffected(year + 1, year)).toBe(true);
    else expect(policyTimingHint(year)).toContain("期内不生效");
  });
});
