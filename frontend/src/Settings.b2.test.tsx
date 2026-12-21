// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { Settings } from "./Settings";
import { demoTimeline } from "./data";
import {
  B2_PRESET_ID,
  B2_PRESET_VERSION,
  createB2Draft,
  readB2Preset,
} from "./domain/b2Preset";
import { detectWorldCapabilities } from "./domain/dataCapabilities";
import { FRONTEND_FALLBACK_PARAMETER_CAPABILITIES } from "./domain/parameterCapabilities";

beforeAll(() => {
  if (!HTMLElement.prototype.scrollIntoView) {
    HTMLElement.prototype.scrollIntoView = vi.fn();
  }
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

function b2Props() {
  const preset = readB2Preset([{
    preset_id: B2_PRESET_ID,
    preset_version: B2_PRESET_VERSION,
    display_name: "课堂 B2 候选（联调）",
    status: "candidate",
    teacher_confirmed: false,
    synthetic: true,
    sample_count: 3000,
    baseline: {
      rates: [0.05, 0.1, 0.2, 0.3, 0.35],
      thresholds: [36000, 144000, 300000, 420000],
      intensity: 1,
      medical_standard: 1500,
    },
  }]);
  const draft = createB2Draft(preset);
  const baselineDraft = createB2Draft(preset);
  const baseline = demoTimeline({ ...draft.classroom, scenario: "baseline" });
  const worlds = { baseline, intervention: baseline };
  return {
    classroom: draft.classroom,
    taxBrackets: draft.taxBrackets,
    onClassroom: vi.fn(),
    onTaxBrackets: vi.fn(),
    onRestore: vi.fn(),
    onClose: vi.fn(),
    effectiveModified: 0,
    unwiredModified: 0,
    resetCount: 0,
    initialGroup: "donation",
    preview: "第 15 年",
    source: "backend" as const,
    capabilities: detectWorldCapabilities(worlds),
    parameterCapabilities: FRONTEND_FALLBACK_PARAMETER_CAPABILITIES,
    worlds,
    year: 15,
    selectedGroup: 0,
    changedNodes: [],
    mode: "b2_preset" as const,
    baselineClassroom: baselineDraft.classroom,
    baselineTaxBrackets: baselineDraft.taxBrackets,
    medicalStandard: draft.medicalStandard,
    baselineMedicalStandard: baselineDraft.medicalStandard,
    onMedicalStandard: vi.fn(),
  };
}

describe("B2 专业设置", () => {
  it("按目录 baseline 初始化税率、门槛和医保标准，隐藏固定金额并清除其入口", () => {
    const props = b2Props();
    const { container } = render(<Settings {...props} />);
    expect(container.querySelector("#pro-amount")).toBeNull();
    expect(screen.getByText(/固定金额已隐藏并清除/)).toBeTruthy();
    const medical = container.querySelector("#pro-medical-standard") as HTMLInputElement;
    expect(medical.value).toBe("1500");
    const firstThreshold = container.querySelector("#pro-tax0Limit") as HTMLInputElement;
    expect(firstThreshold.value).toBe("3.6");
    expect(container.textContent).toContain("万元/户/年");
    expect(screen.getByRole("button", { name: "恢复目录基准" })).toBeTruthy();
  });

  it("医保支持标准以元/户/年编辑并交给 B2 联合覆盖请求", () => {
    const props = b2Props();
    const { container } = render(<Settings {...props} />);
    const medical = container.querySelector("#pro-medical-standard") as HTMLInputElement;
    fireEvent.change(medical, { target: { value: "3000" } });
    expect(props.onMedicalStandard).toHaveBeenCalledWith(3000);
  });
});
