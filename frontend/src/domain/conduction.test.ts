import { describe, expect, it } from "vitest";
import { CLASSROOM_DEFAULTS, demoWorldFrames } from "../data";
import { detectChangedConductionNodes } from "./conduction";

describe("传导链变化检测", () => {
  const previous = demoWorldFrames(CLASSROOM_DEFAULTS);

  it("只高亮后端新旧结果中实际变化的字段", () => {
    const current = {
      baseline: previous.baseline,
      intervention: previous.intervention.map((frame, year) => year === 20
        ? {
          ...frame,
          groups: frame.groups.map((group, index) => index === 0
            ? { ...group, effectiveTaxRate: 0.12, taxPaid: 8 }
            : group),
        }
        : frame),
    };
    expect(detectChangedConductionNodes(previous, current, 20, 0)).toEqual(["taxRate", "taxPaid"]);
    expect(detectChangedConductionNodes(previous, current, 20, 1)).toEqual([]);
  });

  it("缺失值保持中性，只有出现数值差异才计入", () => {
    const current = {
      baseline: previous.baseline,
      intervention: previous.intervention.map((frame, year) => year === 20
        ? {
          ...frame,
          groups: frame.groups.map((group, index) => index === 0
            ? { ...group, taxPaid: null, savings: 15, propertyIncome: undefined }
            : group),
        }
        : frame),
    };
    expect(detectChangedConductionNodes(previous, current, 20, 0)).toEqual(["savings"]);
  });
});
