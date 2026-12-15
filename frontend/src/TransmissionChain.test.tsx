// @vitest-environment jsdom
import { cleanup, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CLASSROOM_DEFAULTS, demoWorldFrames, percent } from "./data";
import type { ConductionFields, WorldFrames, YearFrame } from "./data";
import { TransmissionChain } from "./TransmissionChain";

afterEach(cleanup);

function withGroupFields(
  frames: WorldFrames,
  year: number,
  groupIndex: number,
  policy: ConductionFields,
  baseline: ConductionFields,
): WorldFrames {
  function update(frame: YearFrame, fields: ConductionFields): YearFrame {
    return {
      ...frame,
      groups: frame.groups.map((group, index) => index === groupIndex ? { ...group, ...fields } : group),
    };
  }
  return {
    intervention: frames.intervention.map(frame => frame.year === year ? update(frame, policy) : frame),
    baseline: frames.baseline.map(frame => frame.year === year ? update(frame, baseline) : frame),
  };
}

describe("传导链面板的数据完整度", () => {
  const base = demoWorldFrames(CLASSROOM_DEFAULTS);

  it("全缺失时只显示接入完整模型的说明，不给任何节点补零", () => {
    const { container, queryByText } = render(
      <TransmissionChain worlds={base} year={20} groupIndex={0} />,
    );
    expect(queryByText("该传导链需要接入完整模型后才能展示")).not.toBeNull();
    expect(queryByText("税率")).toBeNull();
    expect(container.querySelector(".chain-node")).toBeNull();
  });

  it("部分缺失时已有节点显示政策干预情景、基准情景和差值，其余节点显示暂无数据", () => {
    const worlds = withGroupFields(base, 20, 0, { taxPaid: 20 }, { taxPaid: 10 });
    const { getByText, container } = render(
      <TransmissionChain worlds={worlds} year={20} groupIndex={0} />,
    );
    const taxNode = getByText("应纳税额").closest("li");
    const rateNode = getByText("税率").closest("li");
    expect(taxNode).not.toBeNull();
    expect(rateNode).not.toBeNull();
    expect(within(taxNode!).getByText("20 万元")).not.toBeNull();
    expect(within(taxNode!).getByText("10 万元")).not.toBeNull();
    expect(within(taxNode!).getByText("+10 万元")).not.toBeNull();
    expect(within(rateNode!).getByText("暂无数据")).not.toBeNull();
    expect(within(rateNode!).getByText("暂无数据")).toBeTruthy();
    expect(within(getByText("家庭储蓄").closest("li")!).getByText("暂无数据")).toBeTruthy();
    expect(container.querySelector('[data-node="taxPaid"]')?.textContent).not.toContain("0.0%");
  });

  it("全有数据时显示五个节点、当前年份与群体、金额和百分点差值", () => {
    const policy: ConductionFields = {
      effectiveTaxRate: 0.15,
      taxableIncome: 80,
      taxPaid: 12,
      socialSecurityFund: 3,
      savings: 20,
      propertyIncome: 4,
    };
    const baseline: ConductionFields = {
      effectiveTaxRate: 0.1,
      taxableIncome: 75,
      taxPaid: 7,
      socialSecurityFund: 2,
      savings: 18,
      propertyIncome: 3,
    };
    const worlds = withGroupFields(base, 20, 2, policy, baseline);
    const { getAllByText, getByText, container } = render(
      <TransmissionChain worlds={worlds} year={20} groupIndex={2} changedNodes={["taxPaid"]} />,
    );
    expect(getByText("第 20 年 · 中等收入 · 组内汇总，金额单位万元")).not.toBeNull();
    expect(container.querySelectorAll(".chain-node")).toHaveLength(5);
    expect(getAllByText(percent.format(0.15)).length).toBeGreaterThan(0);
    expect(getAllByText("+5.0 个百分点").length).toBeGreaterThan(0);
    expect(getAllByText("12 万元").length).toBeGreaterThan(0);
    expect(getAllByText("+5 万元").length).toBeGreaterThan(0);
    expect(container.querySelector('[data-node="taxPaid"]')?.getAttribute("data-highlight")).toBe("true");
    expect(container.querySelector('[data-node="savings"]')?.getAttribute("data-highlight")).toBeNull();
  });
});
