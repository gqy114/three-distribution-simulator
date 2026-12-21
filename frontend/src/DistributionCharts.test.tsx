// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CLASSROOM_DEFAULTS, demoWorldFrames } from "./data";
import type { WorldFrames } from "./data";
import { HouseholdChart, WealthChart } from "./DistributionCharts";

vi.mock("./visuals", () => ({
  groupColor: () => "#000000",
  groupStyle: () => ({}),
  palette: { console: {} },
  useCanvas: () => ({ current: null }),
}));

afterEach(cleanup);

const interaction = {
  active: 0,
  pinned: null,
  onHover: vi.fn(),
  onPin: vi.fn(),
};

function withPopulation(worlds: WorldFrames): WorldFrames {
  const shares = [.05, .15, .2, .25, .35];
  const addPopulation = (frame: WorldFrames["baseline"][number]) => ({
    ...frame,
    groups: frame.groups.map((group, index) => ({
      ...group,
      population: (index + 1) * 100,
      populationShare: shares[index],
      populationAvailable: true,
      populationShareAvailable: true,
    })),
  });
  return {
    baseline: worlds.baseline.map(addPopulation),
    intervention: worlds.intervention.map(addPopulation),
  };
}

function withoutPopulation(worlds: WorldFrames): WorldFrames {
  const stripPopulation = (frame: WorldFrames["baseline"][number]) => ({
    ...frame,
    groups: frame.groups.map(group => ({
      ...group,
      population: null,
      populationShare: null,
      populationAvailable: false,
      populationShareAvailable: false,
    })),
  });
  return {
    baseline: worlds.baseline.map(stripPopulation),
    intervention: worlds.intervention.map(stripPopulation),
  };
}

function withNetWealth(worlds: WorldFrames): WorldFrames {
  const netWealth = [1000, 2000, 3000, 4000, 5000];
  const addNetWealth = (frame: WorldFrames["baseline"][number]) => {
    const groups = frame.groups.map((group, index) => ({
      ...group,
      assets: netWealth[index] + (index + 1) * 10000,
      netWealthWan: netWealth[index],
      wealthShare: netWealth[index] / 15000,
    }));
    return {
      ...frame,
      totalAssets: groups.reduce((sum, group) => sum + group.assets, 0),
      totalNetWealthWan: 15000,
      wealthBasis: "net_wealth" as const,
      groups,
    };
  };
  return {
    baseline: worlds.baseline.map(addNetWealth),
    intervention: worlds.intervention.map(addNetWealth),
  };
}

function withTinyPolicyShareEffect(worlds: WorldFrames): WorldFrames {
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

describe("收入阶层纺锤", () => {
  it("没有人口字段时显示不可用，不回退家庭户数占比", () => {
    render(
      <HouseholdChart
        worlds={withoutPopulation(demoWorldFrames(CLASSROOM_DEFAULTS))}
        year={20}
        progress={0}
        layout="side"
        theme="console"
        interaction={interaction}
      />,
    );

    expect(screen.getByRole("status").textContent).toContain("未以家庭户数替代");
    expect(screen.queryByText("宽度按家庭户数占比")).toBeNull();
  });

  it("演示数据提供独立标注的模拟人口字段，可直接验证纺锤图", () => {
    const worlds = demoWorldFrames(CLASSROOM_DEFAULTS);
    expect(worlds.intervention.every(frame => frame.groups.every(group =>
      group.populationAvailable === true
      && group.populationShareAvailable === true
      && typeof group.population === "number"
      && typeof group.populationShare === "number"))).toBe(true);
    expect(worlds.intervention[20].groups.reduce((sum, group) => sum + (group.populationShare ?? 0), 0)).toBeCloseTo(1, 10);
  });

  it("按 populationShare 展示宽度和人口，户数只作为辅助信息", () => {
    render(
      <HouseholdChart
        worlds={withPopulation(demoWorldFrames(CLASSROOM_DEFAULTS))}
        year={20}
        progress={0}
        layout="side"
        theme="console"
        interaction={interaction}
      />,
    );

    expect(screen.getByLabelText("五个收入组的加权人口与占比，附家庭户数")).toBeTruthy();
    expect(screen.getByText(/低收入 100 人 · \d+ 户 · 较基准情景无差异 · 人口占比 5\.00% · 户数占比/)).toBeTruthy();
    expect(screen.getAllByText("宽度按加权人口占比，户数为辅助指标").length).toBeGreaterThan(0);
  });
});

describe("财富蛋糕口径", () => {
  it("金额读数使用净财富而不是总资产", () => {
    render(
      <WealthChart
        worlds={withNetWealth(demoWorldFrames(CLASSROOM_DEFAULTS))}
        year={20}
        progress={0}
        layout="overlay"
        theme="console"
        interaction={interaction}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "金额" }));

    expect(screen.getAllByText("0.1 亿元").length).toBeGreaterThan(0);
    expect(screen.queryByText("1.1 亿元")).toBeNull();
  });

  it("零净财富年份只暂停依赖占比的饼图，金额仍可读取且下一年恢复", () => {
    const reason = "该年家庭净财富总量为零，净财富占比不可定义";
    const base = withNetWealth(demoWorldFrames(CLASSROOM_DEFAULTS));
    const zeroNetYear = (frame: WorldFrames["baseline"][number], year: number) => year === 20
      ? {
          ...frame,
          totalNetWealthWan: 0,
          wealthSharesVisualizable: false,
          wealthSharesReason: reason,
          groups: frame.groups.map(group => ({
            ...group,
            netWealthWan: 0,
            wealthShare: null,
            wealthShareAvailable: false,
            wealthShareReason: reason,
          })),
        }
      : frame;
    const worlds = {
      baseline: base.baseline.map(zeroNetYear),
      intervention: base.intervention.map(zeroNetYear),
    };
    const { container, rerender } = render(
      <WealthChart
        worlds={worlds}
        year={20}
        progress={0}
        layout="overlay"
        theme="console"
        interaction={interaction}
      />,
    );

    expect(screen.getByRole("status").textContent).toContain("当前财富占比不可用");
    expect(screen.getByRole("status").textContent).toContain(reason);
    expect(container.querySelector("canvas.cake")).toBeNull();
    expect(screen.queryByText("0.0%")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "金额" }));
    expect(screen.getAllByText("0.0 亿元")).toHaveLength(5);

    rerender(
      <WealthChart
        worlds={worlds}
        year={21}
        progress={0}
        layout="overlay"
        theme="console"
        interaction={interaction}
      />,
    );
    expect(screen.queryByText(/当前财富占比不可用/)).toBeNull();
    expect(container.querySelector("canvas.cake")).not.toBeNull();
  });

  it("两个占比同为 10.0% 时仍标注不足 0.1 个百分点的真实微差", () => {
    const { container } = render(
      <WealthChart
        worlds={withTinyPolicyShareEffect(demoWorldFrames(CLASSROOM_DEFAULTS))}
        year={20}
        progress={0}
        layout="side"
        theme="console"
        interaction={interaction}
      />,
    );

    expect(screen.getByTitle("低收入 政策效果 增加不足 0.1 个百分点")).toBeTruthy();
    const detail = container.querySelector("#wealth-detail")?.textContent ?? "";
    expect(detail).toContain("低收入 · 政策干预占比 10.0% · 基准占比 10.0%");
    expect(detail).toContain("占比政策效果 增加不足 0.1 个百分点");
    expect(detail).not.toContain("占比政策效果 无差异");
  });
});
