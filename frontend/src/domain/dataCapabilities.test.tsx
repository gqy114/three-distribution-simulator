import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { DataSourceBadge } from "../DataSourceBadge";
import { ExperimentObservation } from "../ExperimentObservation";
import { PolicyComparison } from "../PolicyComparison";
import { Settings } from "../Settings";
import { CLASSROOM_DEFAULTS, availableClassQuestions, demoWorldFrames } from "../data";
import type { WorldFrames } from "../data";
import { FRONTEND_FALLBACK_PARAMETER_CAPABILITIES } from "./parameterCapabilities";
import { DEFAULT_TAX_BRACKETS } from "./taxBrackets";
import {
  DATA_CAPABILITY_CONFIG,
  detectWorldCapabilities,
  isTotalAssetsDifferenceSignificant,
  quantizeDifference,
} from "./dataCapabilities";
import { differenceText } from "./differenceDisplay";

function sameWorldsWithPolicyTotal(delta: number, fromYear = 0): WorldFrames {
  const baseline = demoWorldFrames(CLASSROOM_DEFAULTS).baseline;
  const intervention = baseline.map((frame, year) => year >= fromYear
    ? { ...frame, totalAssets: frame.totalAssets! + delta }
    : frame);
  return { baseline, intervention };
}

function sameShareDisplayWithTinyPolicyEffect(): WorldFrames {
  const worlds = demoWorldFrames(CLASSROOM_DEFAULTS);
  const withShares = (
    frame: WorldFrames["baseline"][number],
    shares: number[],
  ) => ({
    ...frame,
    groups: frame.groups.map((group, index) => ({
      ...group,
      wealthShare: shares[index],
      wealthShareAvailable: true,
      wealthShareReason: null,
    })),
  });
  return {
    baseline: worlds.baseline.map(frame => frame.year === 20
      ? withShares(frame, [0.10, 0.15, 0.20, 0.15, 0.40])
      : frame),
    intervention: worlds.intervention.map(frame => frame.year === 20
      ? withShares(frame, [0.1004, 0.15, 0.1996, 0.15, 0.40])
      : frame),
  };
}

function tableRow(markup: string, label: string) {
  const rows = markup.match(/<tr class="pe-row"[\s\S]*?<\/tr>/g) ?? [];
  return rows.find(row => row.includes("<th scope=\"row\">" + label + "</th>")) ?? "";
}

describe("数据能力与显示精度", () => {
  it("总资产只有浮点噪声时判为不变，显著差异时判为变化", () => {
    const unchanged = detectWorldCapabilities(sameWorldsWithPolicyTotal(1e-11, 16));
    expect(unchanged.totalAssetsVaries).toBe(false);
    expect(unchanged.maxTotalAssetsDifference).toBeGreaterThan(0);
    expect(unchanged.maxTotalAssetsDifference).toBeLessThan(1e-9);

    const changed = detectWorldCapabilities(sameWorldsWithPolicyTotal(5000, 16));
    expect(changed.totalAssetsVaries).toBe(true);
  });

  it("相对阈值严格在边界上生效", () => {
    const config = { ...DATA_CAPABILITY_CONFIG, totalAssetsRelativeTolerance: 0.01 };
    expect(isTotalAssetsDifferenceSignificant(9.99, 1000, config)).toBe(false);
    expect(isTotalAssetsDifferenceSignificant(10, 1000, config)).toBe(true);
  });

  it("占比和金额按半个显示单位取整，但非零小差值不写成无差异", () => {
    const below = quantizeDifference(10.049, 10, 0.1);
    expect(below).toMatchObject({ direction: 0, magnitude: 0, belowResolution: true, rawDirection: 1 });
    expect(differenceText(below, "百分点", "arrows")).toBe("增加不足 0.1 个百分点");
    expect(differenceText(quantizeDifference(9.951, 10, 0.1), "百分点", "words")).toBe("减少不足 0.1 个百分点");
    expect(differenceText(quantizeDifference(10, 10, 0.1), "百分点", "arrows")).toBe("无差异");
    expect(differenceText(quantizeDifference(1000.2, 1000, 1), "万元", "arrows")).toBe("增加不足 1 万元");
    expect(quantizeDifference(10.05, 10, 0.1)).toMatchObject({ direction: 1, magnitude: 0.1 });
    expect(quantizeDifference(10, 10.05, 0.1)).toMatchObject({ direction: -1, magnitude: 0.1 });
    expect(quantizeDifference(1000.49, 1000, 1)).toMatchObject({ direction: 0, magnitude: 0 });
    expect(quantizeDifference(1000.5, 1000, 1)).toMatchObject({ direction: 1, magnitude: 1 });
  });
});

describe("显示占比相同但政策效果存在微小差异", () => {
  const worlds = sameShareDisplayWithTinyPolicyEffect();
  const capabilities = detectWorldCapabilities(worlds);

  it("政策效果表保留非零方向，不改写成无差异或舍入后的箭头", () => {
    const markup = renderToStaticMarkup(
      <PolicyComparison frames={worlds} year={20} intervention={15} basis="baseline"
        onBasis={vi.fn()} onYear={vi.fn()} reducedMotion active={null}
        capabilities={capabilities} />,
    );
    const row = tableRow(markup, "低收入组财富占比");
    expect(row).toContain("10.0%");
    expect(row).toContain("增加不足 0.1 个百分点");
    expect(row).not.toContain("无差异");
    expect(row).not.toContain("▲");
    expect(row).not.toContain("▼");
  });

  it("自动观察使用不足一个显示单位的文案，不声称没有差异", () => {
    const markup = renderToStaticMarkup(
      <ExperimentObservation frames={worlds} year={20} intervention={15}
        adjustment={null} capabilities={capabilities} />,
    );
    expect(markup).toContain("低收入组财富占比增加不足 0.1 个百分点");
    expect(markup).not.toContain("低收入组财富占比无差异");
    expect(markup).not.toContain("低收入组财富占比高出");
  });
});

describe("总量不变时的界面降级", () => {
  const worlds = sameWorldsWithPolicyTotal(1e-11, 16);
  const capabilities = detectWorldCapabilities(worlds);

  it("课堂问题隐藏总量问题", () => {
    expect(availableClassQuestions(capabilities.totalAssetsVaries).map(item => item.id))
      .toEqual(["lowWealth", "incomeStructure"]);
  });

  it("政策效果表显示无差异，不渲染浮点涨跌", () => {
    const props = {
      frames: worlds,
      year: 20,
      intervention: 15,
      basis: "baseline" as const,
      onBasis: vi.fn(),
      onYear: vi.fn(),
      reducedMotion: true,
      active: null,
      adjustment: null,
      capabilities,
    };
    const markup = renderToStaticMarkup(<PolicyComparison {...props} />);
    expect(tableRow(markup, "家庭总资产")).toContain("无差异");
    expect(tableRow(markup, "家庭总资产")).not.toContain("▲");
    expect(tableRow(markup, "家庭总资产")).not.toContain("▼");
    expect(tableRow(markup, "家庭总资产")).not.toContain("0.00");
    expect(markup).not.toContain("▲");
    expect(markup).not.toContain("▼");
  });

  it("实验观察不生成总资产变化句子并保留限制说明", () => {
    const markup = renderToStaticMarkup(
      <ExperimentObservation frames={worlds} year={20} intervention={15} adjustment={null} capabilities={capabilities} />,
    );
    expect(markup).not.toContain("家庭总资产");
    expect(markup).toContain("这是教学模拟结果，取决于所选参数和模型假设。");
  });
});

describe("存在显著总量差异时的恢复", () => {
  const worlds = sameWorldsWithPolicyTotal(5000, 16);
  const capabilities = detectWorldCapabilities(worlds);

  it("总量问题自动出现", () => {
    expect(availableClassQuestions(capabilities.totalAssetsVaries).map(item => item.id)).toContain("totalAssets");
  });

  it("对比表显示金额涨跌和单位，观察文案包含总资产句子", () => {
    const table = renderToStaticMarkup(
      <PolicyComparison frames={worlds} year={20} intervention={15} basis="baseline"
        onBasis={vi.fn()} onYear={vi.fn()} reducedMotion active={null}
        capabilities={capabilities} />,
    );
    const totalRow = tableRow(table, "家庭总资产");
    expect(totalRow).toContain("▲");
    expect(totalRow).toContain("5,000 万元");
    expect(totalRow).not.toContain("无差异");

    const observation = renderToStaticMarkup(
      <ExperimentObservation frames={worlds} year={20} intervention={15} adjustment={null} capabilities={capabilities} />,
    );
    expect(observation).toContain("家庭总资产");
    expect(observation).toContain("高出 5,000 万元");
    expect(observation).toContain("这是教学模拟结果，取决于所选参数和模型假设。");
  });
});

describe("数据来源与说明", () => {
  it("来源标识随数据源切换", () => {
    expect(renderToStaticMarkup(<DataSourceBadge source="demo" />)).toContain("演示数据");
    expect(renderToStaticMarkup(<DataSourceBadge source="backend" />)).toContain("后端模型");
  });

  it("专业设置的数据来源小节解释总量口径", () => {
    const worlds = sameWorldsWithPolicyTotal(1e-11, 16);
    const markup = renderToStaticMarkup(
      <Settings classroom={CLASSROOM_DEFAULTS} taxBrackets={DEFAULT_TAX_BRACKETS}
        onClassroom={vi.fn()} onTaxBrackets={vi.fn()} onRestore={vi.fn()} onClose={vi.fn()}
        effectiveModified={0} unwiredModified={0} resetCount={0} initialGroup="" preview="第 20 年"
        source="demo" capabilities={detectWorldCapabilities(worlds)}
        parameterCapabilities={FRONTEND_FALLBACK_PARAMETER_CAPABILITIES}
        worlds={worlds} year={20} selectedGroup={0} changedNodes={[]} />,
    );
    expect(markup).toContain("数据来源");
    expect(markup).toContain("演示数据");
    expect(markup).toContain("当前演示数据中，政策只改变财富在各收入群体之间的分配比例，不改变家庭总资产。总资产随政策变化的问题，将在接入完整模型后开放。");
    expect(markup).toContain("演示数据的人口字段按每户 2.8 人模拟生成，只用于验证纺锤图渲染，不代表真实家庭规模或现实统计。");
  });
});

describe("零净财富导致的占比不可用", () => {
  const reason = "该年家庭净财富总量为零，净财富占比不可定义";
  const base = demoWorldFrames(CLASSROOM_DEFAULTS);
  const intervention = base.intervention.map((frame, year) => year === 20
    ? {
        ...frame,
        groups: frame.groups.map((group, index) => index === 0
          ? {
              ...group,
              wealthShare: null,
              wealthShareAvailable: false,
              wealthShareReason: reason,
            }
          : group),
      }
    : frame);
  const worlds = { ...base, intervention };

  it("政策效果表显示不可用，不把 null 转成 0 或 NaN", () => {
    const markup = renderToStaticMarkup(
      <PolicyComparison frames={worlds} year={20} intervention={15} basis="baseline"
        onBasis={vi.fn()} onYear={vi.fn()} reducedMotion active={null} />,
    );
    const row = tableRow(markup, "低收入组财富占比");
    expect(row).toContain("不可用");
    expect(row).not.toContain("NaN");
    expect(row).not.toContain("无差异");
  });

  it("实验观察保留不可用原因，其他有效指标仍生成句子", () => {
    const markup = renderToStaticMarkup(
      <ExperimentObservation frames={worlds} year={20} intervention={15}
        adjustment={null} capabilities={detectWorldCapabilities(worlds)} />,
    );
    expect(markup).toContain("低收入组财富占比不可用（" + reason + "）");
    expect(markup).toContain("高收入组财富占比");
    expect(markup).not.toContain("NaN");
  });
});
