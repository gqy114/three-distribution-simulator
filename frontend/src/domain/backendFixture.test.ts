import { describe, expect, it } from "vitest";
import fixtureText from "./__fixtures__/backend-payload.json?raw";
import { adaptBackendTimeline } from "./backendTimeline";

// 夹具由 scripts/export_contract_fixture.py 从后端真实序列化输出投影生成，
// 虚拟样本（3 户 × 50 年），不代表现实家庭分布。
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

  it.skipIf(import.meta.env.VITE_BACKEND_INTEGRATION !== "true")(
    "把 PR #7 运行时生成的完整后端 JSON 交给前端适配器",
    () => {
      const payload = fixture as {
        baseline: Array<{
          groups: Array<{ savings: { value: number; unit: string } }>;
          charts?: unknown;
        }>;
        funding?: unknown;
      };
      expect(payload.funding).toBeDefined();
      expect(payload.baseline[1].charts).toBeDefined();
      const result = adaptBackendTimeline(fixture, POLICY_YEAR);
      if (!result.frames) throw new Error("后端适配结果不应为空");
      const group = result.frames.baseline[1].groups[0];
      expect(group.savings).toBe(payload.baseline[1].groups[0].savings.value / 10000);
      expect(group.metrics?.savings?.unit).toBe("CNY");
    },
  );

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
        expect(group.netWealthWan).toBeLessThanOrEqual(group.assets + 1e-9);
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
