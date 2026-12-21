// 在一次性前端测试目录执行，目录原文来自真实 HTTP。
import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { readB2Preset } from "./src/domain/b2Preset";

it("读取真实 B2 目录并区分样本户数和人口", () => {
  const catalog = JSON.parse(readFileSync("presets.http.json", "utf8"));
  const preset = readB2Preset(catalog);
  const entry = catalog.find((x: {preset_id: string}) => x.preset_id === preset.presetId);
  expect(preset.sampleCount).toBe(3000);
  expect(preset.sampleCount).toBe(entry.household_count);
  expect(entry.population_count).toBe(7765);
  expect(preset.teacherConfirmed).toBe(false);
  expect(preset.synthetic).toBe(true);
});
