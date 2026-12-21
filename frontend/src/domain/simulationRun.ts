import type { B2Preset } from "./b2Preset";
import type { SimulationInput } from "./taxBrackets";

export type SimulationMode = "local_full" | "b2_preset";

export interface LocalFullSimulationRun {
  mode: "local_full";
  input: SimulationInput;
}

export interface B2PresetSimulationRun {
  mode: "b2_preset";
  input: SimulationInput;
  preset: B2Preset;
  medicalStandard: number;
}

export type SimulationRun = LocalFullSimulationRun | B2PresetSimulationRun;

export function createLocalSimulationRun(input: SimulationInput): LocalFullSimulationRun {
  return { mode: "local_full", input };
}

export function isSimulationRun(value: SimulationRun | SimulationInput): value is SimulationRun {
  return "mode" in value && (value.mode === "local_full" || value.mode === "b2_preset");
}

export function normalizeSimulationRun(value: SimulationRun | SimulationInput): SimulationRun {
  return isSimulationRun(value) ? value : createLocalSimulationRun(value);
}
