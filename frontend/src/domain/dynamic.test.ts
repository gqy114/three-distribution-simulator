import { expect, it } from "vitest";
import { adaptDynamic, order } from "./dynamic";
import { amountWan, totalWan } from "./wealth";

const catalog = {
  preset_id: "classroom_b3_candidate", preset_version: "5.6B-1", sample_hash: "fixture",
  synthetic: true, teacher_confirmed: false, defaults: { grouping: "D_prime", intervention_year: 15 },
  baseline: { intensity: 1, rates: [.05,.1,.2,.3,.35], medical_standard: 1500 },
};
const request = { policy:{intensity:2}, intervention_year:15 };
function sample() {
  function classify(counts: number[]) {
    return counts.map((n,i) => ({
      code:order[i], population:n*2, households:n, populationShare:n/5, householdShare:n/5,
      netWealth:n*10000, wealthShare:n/5,
    }));
  }
  function series(policy: boolean) {
    return Array.from({length:51}, (_,year) => ({
      year, netWealth:50000, fiscal:null, initialGroups:classify([1,1,1,1,1]),
      groups:classify(policy && year>15 ? [0,2,1,1,1] : [1,1,1,1,1]),
    }));
  }
  return { version:"5.6B-1", sampleHash:"fixture", groupOrder:order, config:{...request,grouping:"D_prime"},
    baseline:series(false), intervention:series(true) };
}

it("第16年当前组可为空，初始家庭、基准与前一年度保持独立，元仅转万元一次", () => {
  const raw = sample();
  const {groups, initialGroups} = adaptDynamic(raw,catalog,request);
  const row = groups.intervention[16];
  expect(groups.intervention[15].groups[0].population).toBe(2);
  expect(groups.baseline[16].groups[0].population).toBe(2);
  expect(row.groups[0]).toMatchObject({population:0, households:0, wealthShare:0, netWealthWan:0});
  expect(initialGroups.intervention[16].groups[0]).toMatchObject({population:2, households:1, wealthShare:.2, netWealthWan:1});
  expect(totalWan(row)).toBe(5);
  expect(amountWan(row.groups[1],row)).toBe(2);
  expect(row.totalAssets).toBeUndefined();
  expect(raw.intervention[16].groups[1].netWealth).toBe(20000);
});

it("负净财富保留金额，停用面积占比", () => {
  const raw = sample();
  raw.intervention[16].groups[0].netWealth = -1000;
  raw.intervention[16].groups[1].netWealth += 1000;
  const row = adaptDynamic(raw,catalog,request).groups.intervention[16];
  expect(row.groups[0].wealthShare).toBeNull();
  expect(amountWan(row.groups[0],row)).toBe(-.1);
});

it("拒绝旧策略、错组、缺帧与被改写的初始组", () => {
  const raw = sample();
  expect(()=>adaptDynamic(raw,catalog,{...request,policy:{}})).toThrow();
  raw.intervention[16].initialGroups = raw.intervention[16].groups;
  expect(()=>adaptDynamic(raw,catalog,request)).toThrow();
  const wrong = sample();
  wrong.intervention[1].groups.reverse();
  expect(()=>adaptDynamic(wrong,catalog,request)).toThrow();
  const short = sample();
  short.baseline.pop();
  expect(()=>adaptDynamic(short,catalog,request)).toThrow();
});
