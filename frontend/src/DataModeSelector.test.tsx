// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DataModeSelector } from "./DataModeSelector";
import type { PresetCatalogViewState } from "./DataModeSelector";
import {
  B2_PRESET_ID,
  B2_PRESET_VERSION,
  readB2Preset,
} from "./domain/b2Preset";

afterEach(cleanup);

function preset() {
  return readB2Preset([{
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
}

function readyCatalog(item = preset()): PresetCatalogViewState {
  return { status: "ready", preset: item, metadata: item, error: null };
}

describe("数据模式选择", () => {
  it("默认本地模式仍持续显示 B2 候选标签，且不会把候选设为激活", () => {
    const onB2 = vi.fn();
    render(
      <DataModeSelector
        mode="local_full"
        catalog={readyCatalog()}
        onLocal={vi.fn()}
        onB2={onB2}
      />,
    );
    const local = screen.getByRole("button", { name: /本地教学样本/ });
    const b2 = screen.getByRole("button", { name: /B2 工程预设/ });
    expect(local.getAttribute("aria-pressed")).toBe("true");
    expect(b2.getAttribute("aria-pressed")).toBe("false");
    expect(b2.textContent).toContain("候选 · 未经教师确认");
    expect(screen.getByText(/不是 B2 候选预设/)).toBeTruthy();

    fireEvent.click(b2);
    expect(onB2).toHaveBeenCalledTimes(1);
  });

  it("展示目录中的名称、状态、教师确认、合成标记、样本数和版本", () => {
    render(
      <DataModeSelector
        mode="local_full"
        catalog={readyCatalog()}
        onLocal={vi.fn()}
        onB2={vi.fn()}
      />,
    );
    expect(screen.getByText("课堂 B2 候选（联调）")).toBeTruthy();
    expect(screen.getByText("candidate")).toBeTruthy();
    expect(screen.getByText("否")).toBeTruthy();
    expect(screen.getByText("是")).toBeTruthy();
    expect(screen.getByText("3,000")).toBeTruthy();
    expect(screen.getByText(B2_PRESET_VERSION)).toBeTruthy();
    expect(screen.getByText(/test_only 联调/)).toBeTruthy();
  });

  it("目录错误时提示更新，同时保留下一次主动选择/重读工程模式的入口", () => {
    const onB2 = vi.fn();
    render(
      <DataModeSelector
        mode="local_full"
        catalog={{
          status: "error",
          preset: null,
          metadata: null,
          error: "B2 预设版本不符合要求，请更新前端与 5.4B 服务后重新选择工程模式。",
        }}
        onLocal={vi.fn()}
        onB2={onB2}
      />,
    );
    expect(screen.getByRole("alert").textContent).toContain("请更新");
    expect(screen.getByRole("button", { name: /B2 工程预设/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重新读取工程预设" }));
    expect(onB2).toHaveBeenCalledTimes(1);
  });
});
