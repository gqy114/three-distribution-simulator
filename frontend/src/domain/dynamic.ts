import { GROUPS } from "../data";
import type { WorldFrames, YearFrame } from "../data";
import { FRAME_COUNT } from "./timeline";

export const order = ["low", "lower_mid", "mid", "upper_mid", "high"];
export type View = "groups" | "initialGroups";
export interface Policy { intervention_year: number; policy: { intensity?: number; medical_standard?: number; rates?: number[] } }
export interface Catalog {
  preset_id: string; preset_version: string; sample_hash: string;
  defaults: { grouping: string; intervention_year: number };
  baseline: { intensity: number; medical_standard: number; rates: number[] };
  synthetic: boolean; teacher_confirmed: boolean;
}
interface Group {
  code: string; population: number; households: number; populationShare: number;
  householdShare: number; netWealth: number; wealthShare: number | null;
}
export interface Row {
  year: number; groups: Group[]; initialGroups: Group[]; netWealth: number;
  standard?: number | null; fiscal: Record<string, number | null> | null;
}
export interface ResponseB3 {
  version: string; sampleHash: string; groupOrder: string[];
  config: Policy & {grouping: string}; baseline: Row[]; intervention: Row[];
}
function check(ok: boolean) {
  if (!ok) throw new Error("动态分层数据与课堂版本不符，请检查候选服务。");
}
export function verifyCatalog(c: Catalog) {
  check(c.preset_id === "classroom_b3_candidate" && c.preset_version === "5.6B-1" &&
    c.synthetic && c.teacher_confirmed === false && !!c.sample_hash &&
    c.defaults.grouping === "D_prime" && c.baseline.rates.length === 5 &&
    [...c.baseline.rates, c.baseline.intensity, c.baseline.medical_standard].every(Number.isFinite));
}
function frame(row: Row, year: number, view: View): YearFrame {
  const entries = row[view];
  check(row.year === year && entries.length === GROUPS.length && Number.isFinite(row.netWealth));
  const people = entries.reduce((n, g) => n + g.population, 0);
  const homes = entries.reduce((n, g) => n + g.households, 0);
  check(people > 0 && homes > 0 && Math.abs(entries.reduce((n,g) => n + g.netWealth, 0) - row.netWealth) < 0.01);
  const usable = row.netWealth > 0 && entries.every(g => g.netWealth >= 0 && g.wealthShare !== null);
  return {
    year, wealthBasis: "net_wealth", totalNetWealthWan: row.netWealth / 10000,
    totalHouseholds: homes, wealthSharesVisualizable: usable,
    wealthSharesReason: usable ? null : "当前财富占比不可用",
    groups: entries.map((g, i) => {
      check(g.code === order[i] && Number.isFinite(g.netWealth) &&
        Number.isInteger(g.population) && g.population >= 0 && Number.isInteger(g.households) && g.households >= 0 &&
        Number.isFinite(g.populationShare) && Math.abs(g.populationShare - g.population / people) < 1e-8 &&
        Number.isFinite(g.householdShare) && Math.abs(g.householdShare - g.households / homes) < 1e-8 &&
        (!usable || (typeof g.wealthShare === "number" && Math.abs(g.wealthShare - g.netWealth / row.netWealth) < 1e-8)));
      return { ...GROUPS[i], population: g.population, populationShare: g.populationShare,
        households: g.households, householdShare: g.householdShare,
        populationAvailable: true, populationShareAvailable: true,
        netWealthWan: g.netWealth / 10000, wealthShare: usable ? g.wealthShare : null, wealthShareAvailable: usable };
    }),
  };
}

// 两种分组来自同一次结算。观察视角只选择快照，不进入政策请求。
export function adaptDynamic(data: ResponseB3, catalog: Catalog, request: Policy) {
  verifyCatalog(catalog);
  check(data.version === catalog.preset_version && data.sampleHash === catalog.sample_hash &&
    data.groupOrder.join() === order.join() && data.config.grouping === "D_prime" &&
    data.config.intervention_year === request.intervention_year &&
    data.baseline.length === FRAME_COUNT && data.intervention.length === FRAME_COUNT);
  check(data.config.policy.intensity === request.policy.intensity &&
    data.config.policy.medical_standard === request.policy.medical_standard &&
    data.config.policy.rates?.join() === request.policy.rates?.join());
  function worlds(view: View): WorldFrames {
    return { baseline: data.baseline.map((r,y) => frame(r,y,view)),
      intervention: data.intervention.map((r,y) => frame(r,y,view)) };
  }
  const groups = worlds("groups"), initialGroups = worlds("initialGroups");
  const origin = groups.baseline[0].groups;
  for (const key of ["baseline", "intervention"] as const) {
    initialGroups[key].forEach((r,y) => {
      check(r.groups.every((g,i) => g.population === origin[i].population && g.households === origin[i].households));
      check(groups[key][y].totalHouseholds === r.totalHouseholds &&
        groups[key][y].groups.reduce((n,g) => n + g.population!, 0) === origin.reduce((n,g) => n + g.population!, 0));
    });
  }
  return { groups, initialGroups, data };
}
