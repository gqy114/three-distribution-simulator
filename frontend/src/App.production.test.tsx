// @vitest-environment jsdom
import { renderToStaticMarkup } from "react-dom/server";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { CLASSROOM_DEFAULTS, demoWorldFrames } from "./data";

vi.mock("./TrendChart", () => ({ TrendChart: () => null }));
vi.mock("./DistributionCharts", () => ({ WealthChart: () => null, HouseholdChart: () => null }));
vi.mock("./PolicyComparison", () => ({ PolicyComparison: () => null }));

const units = { money: "wan-yuan", shares: "ratio", taxRates: "ratio", households: "household" } as const;

function validPayload() {
  const worlds = demoWorldFrames(CLASSROOM_DEFAULTS);
  return { units, baseline: worlds.baseline, intervention: worlds.intervention };
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("正式入口的数据来源", () => {
  it("生产构建没有 loader 时显示数据不可用，不静默回退演示数据", () => {
    vi.stubEnv("DEV", false);
    const markup = renderToStaticMarkup(<App />);

    expect(markup).toContain("数据不可用");
    expect(markup).toContain("当前构建未注入真实后端 loader");
    expect(markup).not.toContain("开发预览 · 演示数据");
    expect(markup).toContain('data-source="unavailable"');
    expect(markup).not.toContain("政策效果总览");
  });

  it("开发模式没有 loader 时明确标记为开发预览", () => {
    vi.stubEnv("DEV", true);
    const markup = renderToStaticMarkup(<App />);

    expect(markup).toContain("开发预览 · 演示数据");
    expect(markup).toContain("演示数据");
  });

  it("新请求失败时不把旧结果显示在新情景标题下", async () => {
    vi.stubEnv("DEV", false);
    const loader = vi.fn()
      .mockResolvedValueOnce(validPayload())
      .mockRejectedValueOnce(new Error("后端请求失败"));
    const { container } = render(<App loadSimulation={loader} />);

    await waitFor(() => expect(screen.getByText("实验观察")).toBeTruthy());
    const redistributionButton = container.querySelector('button[data-scenario="redistribution"]');
    if (!(redistributionButton instanceof HTMLButtonElement)) {
      throw new Error("找不到再分配情景按钮");
    }
    fireEvent.click(redistributionButton);

    expect(await screen.findByText("后端计算失败", {}, { timeout: 3000 })).toBeTruthy();
    expect(screen.queryByText("实验观察")).toBeNull();
    expect(loader).toHaveBeenCalledTimes(2);
  });
});
