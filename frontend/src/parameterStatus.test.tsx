// @vitest-environment jsdom
import { cleanup, render, within } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { CustomParameterBadge } from "./CustomParameterBadge";
import { Settings } from "./Settings";
import { CLASSROOM_DEFAULTS, demoWorldFrames } from "./data";
import type { ClassroomSettings, WorldFrames } from "./data";
import { countModifiedParameters } from "./domain/parameterModification";
import {
  FRONTEND_FALLBACK_PARAMETER_CAPABILITIES,
} from "./domain/parameterCapabilities";
import type { ParameterCapabilities } from "./domain/parameterCapabilities";
import { cloneTaxBrackets, DEFAULT_TAX_BRACKETS } from "./domain/taxBrackets";
import type { TaxBracket } from "./domain/taxBrackets";

beforeAll(() => {
  if (typeof HTMLDialogElement === "undefined") return;
  HTMLDialogElement.prototype.showModal = function showModal() {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close() {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
});

afterEach(cleanup);

const backendTax: ParameterCapabilities = {
  source: "backend",
  supportedParameters: ["tax0"],
};

function changedTaxRate(): TaxBracket[] {
  const brackets = cloneTaxBrackets(DEFAULT_TAX_BRACKETS);
  brackets[0] = { ...brackets[0], rate: 0.06 };
  return brackets;
}

describe("参数接入状态与自定义标记", () => {
  it("修改未接入税率不计入已生效，后端声明接入后同一次修改立即变为已生效", () => {
    const brackets = changedTaxRate();
    expect(countModifiedParameters(CLASSROOM_DEFAULTS, brackets, FRONTEND_FALLBACK_PARAMETER_CAPABILITIES))
      .toMatchObject({ effective: 0, unwired: 1 });
    expect(countModifiedParameters(CLASSROOM_DEFAULTS, brackets, backendTax))
      .toMatchObject({ effective: 1, unwired: 0 });

    const { queryByText, rerender } = render(
      <CustomParameterBadge classroom={CLASSROOM_DEFAULTS} taxBrackets={brackets}
        capabilities={FRONTEND_FALLBACK_PARAMETER_CAPABILITIES} />,
    );
    expect(queryByText("含自定义参数")).toBeNull();

    rerender(
      <CustomParameterBadge classroom={CLASSROOM_DEFAULTS} taxBrackets={brackets} capabilities={backendTax} />,
    );
    expect(queryByText("含自定义参数")).not.toBeNull();
  });

  it("已接入的课堂参数被修改时显示自定义标记，门槛修改也单独计数", () => {
    const classroom: ClassroomSettings = { ...CLASSROOM_DEFAULTS, strength: 1.5 };
    const brackets = cloneTaxBrackets(DEFAULT_TAX_BRACKETS);
    brackets[1] = { ...brackets[1], upTo: 100 };
    const counts = countModifiedParameters(classroom, brackets, FRONTEND_FALLBACK_PARAMETER_CAPABILITIES);
    expect(counts).toMatchObject({ effective: 1, unwired: 1 });

    const { queryByText } = render(
      <CustomParameterBadge classroom={classroom} taxBrackets={brackets}
        capabilities={FRONTEND_FALLBACK_PARAMETER_CAPABILITIES} />,
    );
    expect(queryByText("含自定义参数")).not.toBeNull();
  });

  it("专业设置的接入标签和计数由能力声明驱动，不依赖组件内硬编码", () => {
    const brackets = changedTaxRate();
    const worlds: WorldFrames = demoWorldFrames(CLASSROOM_DEFAULTS);
    const props = {
      classroom: CLASSROOM_DEFAULTS,
      taxBrackets: brackets,
      onClassroom: vi.fn(),
      onTaxBrackets: vi.fn(),
      onRestore: vi.fn(),
      onClose: vi.fn(),
      resetCount: 0,
      initialGroup: "",
      preview: "第 20 年",
      source: "demo" as const,
      capabilities: {
        totalAssetsVaries: false,
        maxTotalAssetsDifference: 0,
        referenceTotalAssets: 100,
        relativeTotalAssetsDifference: 0,
      },
      worlds,
      year: 20,
      selectedGroup: 0,
      changedNodes: [],
    };
    const { getByText, rerender } = render(
      <Settings {...props} effectiveModified={0} unwiredModified={1}
        parameterCapabilities={FRONTEND_FALLBACK_PARAMETER_CAPABILITIES} />,
    );
    expect(getByText("已生效 0 项 / 暂未接入 1 项")).not.toBeNull();
    const taxRow = getByText("第 1 档税率").closest(".parameter");
    expect(taxRow).not.toBeNull();
    expect(within(taxRow as HTMLElement).getByText("暂不影响曲线")).not.toBeNull();
    expect(within(taxRow as HTMLElement).getByText("已记录，当前不会改变图表。")).not.toBeNull();

    rerender(
      <Settings {...props} effectiveModified={1} unwiredModified={0}
        parameterCapabilities={backendTax} />,
    );
    expect(getByText("已生效 1 项 / 暂未接入 0 项")).not.toBeNull();
    const updatedRow = getByText("第 1 档税率").closest(".parameter");
    expect(within(updatedRow as HTMLElement).getByText("已接入")).not.toBeNull();
    expect(within(updatedRow as HTMLElement).queryByText("暂不影响曲线")).toBeNull();
    expect(within(updatedRow as HTMLElement).queryByText("已记录，当前不会改变图表。")).toBeNull();
    const secondRow = getByText("第 2 档税率").closest(".parameter");
    expect(within(secondRow as HTMLElement).getByText("暂不影响曲线")).not.toBeNull();
  });
});
