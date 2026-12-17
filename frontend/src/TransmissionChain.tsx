import { DATA_CAPABILITY_CONFIG, quantizeDifference } from "./domain/dataCapabilities";
import { CONDUCTION_NODES, readConductionValue } from "./domain/conduction";
import type { ConductionNodeId } from "./domain/conduction";
import { GROUPS, money, percent } from "./data";
import type { WorldFrames } from "./data";

interface Props {
  worlds: WorldFrames;
  year: number;
  groupIndex: number;
  changedNodes?: readonly ConductionNodeId[];
}

function valueText(value: number | null | undefined, kind: "rate" | "money") {
  if (value === undefined || value === null) return "暂无数据";
  return kind === "rate" ? percent.format(value) : money.format(value) + " 万元";
}

function differenceText(policy: number, baseline: number, kind: "rate" | "money") {
  const policyValue = kind === "rate" ? policy * 100 : policy;
  const baselineValue = kind === "rate" ? baseline * 100 : baseline;
  const difference = quantizeDifference(
    policyValue,
    baselineValue,
    kind === "rate" ? DATA_CAPABILITY_CONFIG.shareDisplayStep : DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep,
  );
  if (difference.direction === 0) return { text: "无差异", direction: 0 };
  const magnitude = kind === "rate"
    ? difference.magnitude.toFixed(1) + " 个百分点"
    : money.format(difference.magnitude) + " 万元";
  return {
    text: (difference.direction > 0 ? "+" : "−") + magnitude,
    direction: difference.direction,
  };
}

export function TransmissionChain({ worlds, year, groupIndex, changedNodes = [] }: Props) {
  const safeGroup = Math.max(0, Math.min(GROUPS.length - 1, groupIndex));
  const group = GROUPS[safeGroup];
  const policyFrame = worlds.intervention[year];
  const baselineFrame = worlds.baseline[year];
  const nodeData = CONDUCTION_NODES.map(node => {
    const policy = readConductionValue(policyFrame.groups[safeGroup], node.field);
    const baseline = readConductionValue(baselineFrame.groups[safeGroup], node.field);
    const hasPolicy = policy !== undefined && policy !== null;
    const hasBaseline = baseline !== undefined && baseline !== null;
    return { node, policy, baseline, hasPolicy, hasBaseline, available: hasPolicy || hasBaseline };
  });
  const anyAvailable = nodeData.some(item => item.available);

  return (
    <section className="transmission-chain" aria-labelledby="transmission-title">
      <div className="transmission-heading">
        <div>
          <h3 id="transmission-title">传导链</h3>
          <p>第 {year} 年 · {group.label} · 组内汇总，金额单位万元</p>
        </div>
      </div>
      {!anyAvailable ? (
        <p className="transmission-empty">该传导链需要接入完整模型后才能展示</p>
      ) : (
        <ol className="chain-flow" aria-label="三次分配与财产收入传导链">
          {nodeData.map(({ node, policy, baseline, available }) => {
            const difference = typeof policy === "number" && typeof baseline === "number"
              ? differenceText(policy, baseline, node.kind)
              : null;
            return (
              <li key={node.id} className="chain-node" data-node={node.id} data-missing={!available}
                data-highlight={changedNodes.includes(node.id) || undefined}>
                <strong>{node.label}</strong>
                {!available ? <p className="chain-missing">暂无数据</p> : (
                  <dl>
                    <div><dt>政策干预情景</dt><dd>{valueText(policy, node.kind)}</dd></div>
                    <div><dt>基准情景</dt><dd>{valueText(baseline, node.kind)}</dd></div>
                    <div><dt>差值</dt><dd data-direction={difference?.direction ?? 0}>{difference?.text ?? "暂无数据"}</dd></div>
                  </dl>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
