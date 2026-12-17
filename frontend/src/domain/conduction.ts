import type { ConductionFields, GroupFrame, WorldFrames } from "../data";

export type ConductionNodeId = "taxRate" | "taxPaid" | "socialSecurityFund" | "savings" | "propertyIncome";

export interface ConductionNodeDefinition {
  id: ConductionNodeId;
  label: string;
  field: keyof ConductionFields;
  kind: "rate" | "money";
}

export const CONDUCTION_NODES: readonly ConductionNodeDefinition[] = [
  { id: "taxRate", label: "税率", field: "effectiveTaxRate", kind: "rate" },
  { id: "taxPaid", label: "应纳税额", field: "taxPaid", kind: "money" },
  { id: "socialSecurityFund", label: "社保专项资金", field: "socialSecurityFund", kind: "money" },
  { id: "savings", label: "家庭储蓄", field: "savings", kind: "money" },
  { id: "propertyIncome", label: "下一年度财产收入", field: "propertyIncome", kind: "money" },
];

export function readConductionValue(group: GroupFrame, field: keyof ConductionFields) {
  return group[field];
}

function sameOptional(left: number | null | undefined, right: number | null | undefined) {
  return (left ?? null) === (right ?? null);
}

// 只比较后端已经提供的字段，用于识别一次重新取数后哪些传导节点发生变化。
export function detectChangedConductionNodes(
  previous: WorldFrames,
  current: WorldFrames,
  year: number,
  groupIndex: number,
): ConductionNodeId[] {
  return CONDUCTION_NODES.flatMap(node => {
    const oldIntervention = readConductionValue(previous.intervention[year].groups[groupIndex], node.field);
    const oldBaseline = readConductionValue(previous.baseline[year].groups[groupIndex], node.field);
    const newIntervention = readConductionValue(current.intervention[year].groups[groupIndex], node.field);
    const newBaseline = readConductionValue(current.baseline[year].groups[groupIndex], node.field);
    return sameOptional(oldIntervention, newIntervention) && sameOptional(oldBaseline, newBaseline) ? [] : [node.id];
  });
}
