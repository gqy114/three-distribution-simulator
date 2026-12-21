import { describe, expect, it } from "vitest";
import fixtureText from "./__fixtures__/backend-payload.json?raw";
import summaryText from "./__fixtures__/backend-summary-payload.json?raw";
import zeroText from "./__fixtures__/backend-zero-summary-payload.json?raw";
import { adaptBackendTimeline } from "./backendTimeline";

// 旧夹具由 scripts/export_contract_fixture.py 投影；summary 与 zero 夹具由
// 2026-12-20 的 FastAPI TestClient 对真实 /api/compare 5 户 × 50 年响应投影生成。
// 三者都是虚拟教学样本，不代表现实家庭分布或教师确认参数。
const fixture: unknown = JSON.parse(fixtureText);
const POLICY_YEAR = 15;

describe("真实后端序列化 JSON 夹具", () => {
  it("能被前端适配器读取：51 个年份、五组、政策年前一致", () => {
    const result = adaptBackendTimeline(fixture, POLICY_YEAR);
    expect(result.source).toBe("backend");
    if (!result.frames) throw new Error("后端适配结果不应为空");
    expect(result.frames.baseline).toHaveLength(51);
    expect(result.frames.intervention).toHaveLength(51);
    expect(result.frames.baseline.map(frame => frame.year)).toEqual(Array.from({ length: 51 }, (_, year) => year));
    expect(result.frames.baseline[0].groups).toHaveLength(5);
    expect(result.frames.intervention[0]).toEqual(result.frames.baseline[0]);
    expect(result.frames.intervention[POLICY_YEAR]).toEqual(result.frames.baseline[POLICY_YEAR]);
    expect(result.frames.intervention[POLICY_YEAR + 1]).not.toEqual(result.frames.baseline[POLICY_YEAR + 1]);
  });

  it("读取真实 summary 响应：不要求 full-only charts，包含帧级 Metric 和 50 项年度资金流", () => {
    const payload = JSON.parse(summaryText) as {
      outputLevel: string;
      charts?: unknown;
      baseline: Array<{
        groups: Array<{ savings: { value: number; unit: string } }>;
      }>;
    };
    expect(payload.outputLevel).toBe("summary");
    expect(payload.charts).toBeUndefined();

    const result = adaptBackendTimeline(JSON.parse(summaryText), POLICY_YEAR);
    if (!result.frames || !result.funding) throw new Error("真实 summary 适配结果不应为空");
    expect(result.outputLevel).toBe("summary");
    expect(result.frames.baseline).toHaveLength(51);
    expect(result.funding.baseline).toHaveLength(50);
    expect(result.funding.intervention).toHaveLength(50);
    expect(result.funding.baseline[0].year).toBe(1);
    expect(result.funding.intervention[14].year).toBe(15);
    expect(result.frames.baseline[0].socialSecurityFund).toBeNull();
    expect(result.frames.baseline[0].metrics?.socialSecurityFund).toMatchObject({
      value: null,
      unit: "CNY/year",
      available: false,
    });
    expect(result.frames.baseline[1].groups[0].savings)
      .toBe(payload.baseline[1].groups[0].savings.value / 10000);
    expect(result.frames.baseline[1].groups[0].metrics?.savings?.unit).toBe("CNY");
    expect(result.funding.baseline[0].government.taxTotal).toBeGreaterThan(0);
    expect(result.funding.baseline[0].government.medicalActualPayment).toBeGreaterThanOrEqual(0);
  });

  it("读取真实零净财富 summary：第 0 年合法 null 占比不抛错，后续恢复且保留真实零值", () => {
    const result = adaptBackendTimeline(JSON.parse(zeroText), POLICY_YEAR);
    if (!result.frames) throw new Error("零净财富适配结果不应为空");
    expect(result.outputLevel).toBe("summary");
    expect(result.frames.baseline).toHaveLength(51);
    expect(result.frames.intervention[0]).toEqual(result.frames.baseline[0]);

    const zeroNetFrame = result.frames.baseline[0];
    expect(zeroNetFrame.wealthSharesVisualizable).toBe(false);
    expect(zeroNetFrame.wealthSharesReason).toContain("总净财富非正");
    expect(zeroNetFrame.groups.every(group => group.wealthShare === null)).toBe(true);
    expect(zeroNetFrame.groups.every(group => group.wealthShareAvailable === false)).toBe(true);
    expect(zeroNetFrame.groups[0].wealthShareReason).toContain("净财富结构不适合");
    expect(zeroNetFrame.socialSecurityFund).toBeNull();
    expect(zeroNetFrame.metrics?.socialSecurityFund?.available).toBe(false);

    const recovered = result.frames.baseline[1];
    expect(recovered.wealthSharesVisualizable).toBe(true);
    expect(recovered.groups[0].wealthShare).toBe(0);
    expect(typeof recovered.groups[1].wealthShare).toBe("number");
    expect(recovered.groups.reduce((sum, group) => sum + (group.wealthShare ?? 0), 0)).toBeCloseTo(1, 9);
    expect(recovered.groups[0].population).toBeGreaterThan(0);
  });

  it("Metric 对象被转换成数字并保留单位，不把对象当数字", () => {
    const result = adaptBackendTimeline(fixture, POLICY_YEAR);
    if (!result.frames) throw new Error("后端适配结果不应为空");
    const group = result.frames.baseline[1].groups[0];
    expect(typeof group.savings).toBe("number");
    expect(Number.isFinite(group.savings as number)).toBe(true);
    expect(group.metrics?.savings?.unit).toBe("CNY");
    expect(group.metrics?.savings?.available).toBe(true);
    expect(group.savings).toBe(group.metrics?.savings?.value! / 10000);
  });

  it("财富口径取净财富：金额与占比同口径，且声明 wealthBasis", () => {
    const result = adaptBackendTimeline(fixture, POLICY_YEAR);
    if (!result.frames) throw new Error("后端适配结果不应为空");
    const frame = result.frames.baseline[1];
    expect(frame.wealthBasis).toBe("net_wealth");
    for (const group of frame.groups) {
      expect(group.netWealthWan === null || typeof group.netWealthWan === "number").toBe(true);
      if (typeof group.netWealthWan === "number") {
        // 净财富 = 总资产 − 负债，不超过总资产
        expect(group.netWealthWan).toBeLessThanOrEqual(group.assets! + 1e-9);
      }
    }
    const totalNet = frame.groups.reduce((sum, group) => sum + (group.netWealthWan ?? 0), 0);
    expect(Math.abs(totalNet - (frame.totalNetWealthWan ?? 0))).toBeLessThan(1e-6);
  });

  it("人口字段来自加权人口：与户数、户数占比分开，空组不产生 NaN", () => {
    const result = adaptBackendTimeline(fixture, POLICY_YEAR);
    if (!result.frames) throw new Error("后端适配结果不应为空");
    const groups = result.frames.baseline[1].groups;
    const population = groups.reduce((sum, group) => sum + (group.population ?? 0), 0);
    expect(population).toBeGreaterThan(0);
    const shareSum = groups.reduce((sum, group) => sum + (group.populationShare ?? 0), 0);
    expect(Math.abs(shareSum - 1)).toBeLessThan(1e-9);
    for (const group of groups) {
      expect(Number.isFinite(group.population ?? 0)).toBe(true);
      expect(Number.isFinite(group.populationShare ?? 0)).toBe(true);
      if (group.population === 0) expect(group.populationShare).toBe(0);
    }
    // 本样本有 5 组中 3 组有家庭，其余空组的户数与人口都应为 0
    expect(groups.some(group => group.population === 0 && group.households === 0)).toBe(true);
  });
});
