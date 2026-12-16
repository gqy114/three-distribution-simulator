// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CLASSROOM_DEFAULTS, demoWorldFrames } from "./data";
import type { WorldFrames } from "./data";
import { HouseholdChart } from "./DistributionCharts";

vi.mock("./visuals", () => ({
  groupColor: () => "#000000",
  groupStyle: () => ({}),
  palette: { console: {} },
  useCanvas: () => ({ current: null }),
}));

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

describe("收入阶层纺锤", () => {
  it("没有人口字段时显示不可用，不回退家庭户数占比", () => {
    render(
      <HouseholdChart
        worlds={demoWorldFrames(CLASSROOM_DEFAULTS)}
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
    expect(screen.getByText(/低收入 100 人（5\.0%）· \d+ 户 · 较基准情景无差异/)).toBeTruthy();
    expect(screen.getAllByText("宽度按加权人口占比，户数为辅助指标").length).toBeGreaterThan(0);
  });
});
