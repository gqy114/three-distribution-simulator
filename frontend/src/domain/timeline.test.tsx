import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { CLASSROOM_DEFAULTS, demoWorldFrames, formatShare, metricValue } from "../data";
import { PolicyComparison } from "../PolicyComparison";
import { clampTimelinePosition, crossesPolicyBoundary, isAffected, NO_POLICY_EFFECT, observationYear, referenceYear, snapshotProgress } from "./timeline";

describe("年末快照与政策边界", () => {
  // 用完整快照比较，覆盖金额、户数及占比。
  it.each([
    { intervention: 0, expected: 1, label: "第 1 年" },
    { intervention: 15, expected: 16, label: "第 16 年" },
    { intervention: 50, expected: undefined, label: "观测期内无差异" },
  ])("政策第 $intervention 年起，首次差异 $label", ({ intervention, expected }) => {
    for (const scenario of ["baseline", "redistribution", "donation"] as const) {
      const { intervention: policyFrames, baseline } = demoWorldFrames({ ...CLASSROOM_DEFAULTS, scenario, intervention });
      expect(policyFrames).toHaveLength(51);
      expect(policyFrames[0]).toEqual(baseline[0]);
      for (const frame of policyFrames) {
        if (!isAffected(frame.year, intervention)) expect(frame).toEqual(baseline[frame.year]);
      }
      const first = policyFrames.find(frame => frame.groups.some((group, index) =>
        group.assets !== baseline[frame.year].groups[index].assets))?.year;
      expect(first).toBe(scenario === "baseline" ? undefined : expected);
    }
  });

  it("拖动保留边界与小数，影响只在第 16 年末出现", () => {
    expect([-1, 0, 15.9, 50, 51].map(clampTimelinePosition)).toEqual([0, 0, 15.9, 50, 50]);
    expect(snapshotProgress(15.9, 15)).toBe(0);
    expect(crossesPolicyBoundary(15, 15.9, 15)).toBe(false);
    expect(crossesPolicyBoundary(15.9, 16, 15)).toBe(true);
    expect(crossesPolicyBoundary(0, 1, 0)).toBe(true);
    expect(crossesPolicyBoundary(49, 50, 50)).toBe(false);
    expect([0, 5, 10, 50].map(offset => observationYear(15, offset))).toEqual([15, 20, 25, 50]);
    expect(observationYear(50, 5)).toBe(50);
  });

  it.each([0, 15])("实施时对比表读取第 %i 年末", intervention => {
    const frames = demoWorldFrames({ ...CLASSROOM_DEFAULTS, intervention });
    const props = { frames, intervention, basis: "before" as const, onBasis: vi.fn(), onYear: vi.fn(), reducedMotion: true, active: null, adjustment: null };
    expect(renderToStaticMarkup(<PolicyComparison {...props} year={intervention} />)).toContain(NO_POLICY_EFFECT);
    const markup = renderToStaticMarkup(<PolicyComparison {...props} year={20} />);
    expect(markup).toContain("实施时 · 第 " + intervention + " 年末");
    const value = formatShare(metricValue(frames.intervention[referenceYear(intervention)], "lowWealth"));
    expect(markup).toContain('<td><span class="pe-rolling">' + value + "</span></td>");
  });
});
