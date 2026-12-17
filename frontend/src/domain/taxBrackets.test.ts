import { describe, expect, it } from "vitest";
import { CLASSROOM_DEFAULTS } from "../data";
import {
  cloneTaxBrackets,
  createSimulationInput,
  DEFAULT_TAX_BRACKETS,
  percentToRate,
  rateToPercent,
  validateTaxBrackets,
} from "./taxBrackets";
import type { TaxBracket } from "./taxBrackets";

describe("五档税率输入校验", () => {
  it("默认配置包含五档、尾档无上限且没有虚构前四档门槛", () => {
    expect(DEFAULT_TAX_BRACKETS).toHaveLength(5);
    expect(DEFAULT_TAX_BRACKETS.slice(0, 4).map(item => item.upTo)).toEqual([undefined, undefined, undefined, undefined]);
    expect(DEFAULT_TAX_BRACKETS[4].upTo).toBeNull();
    expect(validateTaxBrackets(DEFAULT_TAX_BRACKETS)).toEqual([]);
  });

  it("税率超出 0～1 或档数不为五档时给出错误", () => {
    const brackets = cloneTaxBrackets(DEFAULT_TAX_BRACKETS);
    brackets[0].rate = -0.01;
    brackets[2].rate = 1.01;
    expect(validateTaxBrackets(brackets).filter(issue => issue.field === "rate")).toHaveLength(2);
    expect(validateTaxBrackets(brackets.slice(0, 4)).some(issue => issue.field === "brackets")).toBe(true);
  });

  it("门槛须大于零、只有尾档可为空，并且已填门槛严格递增", () => {
    const zero: TaxBracket[] = [
      { upTo: 0, rate: 0.05 },
      { upTo: undefined, rate: 0.1 },
      { upTo: undefined, rate: 0.2 },
      { upTo: undefined, rate: 0.3 },
      { upTo: null, rate: 0.35 },
    ];
    expect(validateTaxBrackets(zero).some(issue => issue.field === "upTo" && issue.severity === "error")).toBe(true);

    const missingLast: TaxBracket[] = [
      { upTo: 30, rate: 0.05 },
      { upTo: 60, rate: 0.1 },
      { upTo: 90, rate: 0.2 },
      { upTo: 120, rate: 0.3 },
      { upTo: 180, rate: 0.35 },
    ];
    expect(validateTaxBrackets(missingLast).some(issue => issue.message.includes("最后一档上限必须为空"))).toBe(true);

    const descending: TaxBracket[] = [
      { upTo: 100, rate: 0.05 },
      { upTo: undefined, rate: 0.1 },
      { upTo: 80, rate: 0.2 },
      { upTo: 120, rate: 0.3 },
      { upTo: null, rate: 0.35 },
    ];
    expect(validateTaxBrackets(descending).find(issue => issue.bracket === 2)?.message).toContain("第 1 档");

    const equal: TaxBracket[] = [
      { upTo: 100, rate: 0.05 },
      { upTo: 100, rate: 0.1 },
      { upTo: 120, rate: 0.2 },
      { upTo: 200, rate: 0.3 },
      { upTo: null, rate: 0.35 },
    ];
    expect(validateTaxBrackets(equal).some(issue => issue.bracket === 1 && issue.severity === "error")).toBe(true);
  });

  it("非尾档不得无上限，末档无上限之外的值也报错", () => {
    const brackets = cloneTaxBrackets(DEFAULT_TAX_BRACKETS);
    const editable = cloneTaxBrackets(brackets);
    editable[1].upTo = null;
    editable[4].upTo = 500;
    const issues = validateTaxBrackets(editable);
    expect(issues.some(issue => issue.bracket === 1 && issue.message.includes("只有最后一档"))).toBe(true);
    expect(issues.some(issue => issue.bracket === 4 && issue.message.includes("最后一档上限必须为空"))).toBe(true);
  });

  it("税率随档位下降或超出初始值上下 5 个百分点时阻止提交", () => {
    const brackets = cloneTaxBrackets(DEFAULT_TAX_BRACKETS);
    brackets[2].rate = 0.08;
    expect(validateTaxBrackets(brackets).some(item => item.field === "rateOrder" && item.severity === "error")).toBe(true);
    expect(validateTaxBrackets(brackets).some(item => item.field === "rate" && item.severity === "error")).toBe(true);
    brackets[2].rate = 0.25;
    brackets[3].rate = 0.24;
    expect(validateTaxBrackets(brackets).some(item => item.field === "rateOrder" && item.severity === "error")).toBe(true);
  });

  it("百分数与内部 0～1 比率往返保持精度，统一输入只携带用户输入", () => {
    expect(percentToRate(12.5)).toBe(0.125);
    expect(rateToPercent(0.125)).toBe(12.5);
    const brackets = cloneTaxBrackets(DEFAULT_TAX_BRACKETS);
    brackets[0].rate = 0.06;
    const input = createSimulationInput(CLASSROOM_DEFAULTS, brackets);
    expect(input.units).toEqual({
      taxRate: "ratio",
      taxThreshold: "yuan-per-household-year",
    });
    expect(input.taxBrackets[0].rate).toBe(0.06);
    brackets[0].upTo = 30;
    const converted = createSimulationInput(CLASSROOM_DEFAULTS, brackets);
    expect(converted.taxBrackets[0].upTo).toBe(300000);
    brackets[0].rate = 0.07;
    expect(input.taxBrackets[0].rate).toBe(0.06);
  });
});
