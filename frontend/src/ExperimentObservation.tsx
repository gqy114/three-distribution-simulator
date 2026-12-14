import { percent, shareDifference } from "./data";
import type { YearFrame } from "./data";

function describeChange(current: number, reference: number) {
  const delta = shareDifference(current, reference);
  if (delta === 0) return "变化不明显";
  const magnitude = Math.abs(delta);
  const direction = delta > 0 ? "上升" : "下降";
  const degree = magnitude < 0.5 ? "略有" : magnitude < 2 ? "有所" : "";
  return degree + direction + " " + magnitude.toFixed(1) + " 个百分点";
}

interface Props {
  frame: YearFrame;
  initial: YearFrame;
  before: YearFrame | null;
  intervention: number | null;
  comparison: { label: string; frame: YearFrame } | null;
  adjustment: string | null;
}

export function ExperimentObservation({ frame, initial, before, intervention, comparison, adjustment }: Props) {
  const policyActive = intervention !== null && before !== null && frame.year >= intervention;
  const baseline = policyActive ? before! : initial;
  const baselineLabel = policyActive ? "政策前" : "第 0 年";
  const lowWealth = frame.groups[0].wealthShare;
  const middleHouseholds = frame.groups[2].householdShare;
  const highWealth = frame.groups[4].wealthShare;

  const firstSentence = "较" + baselineLabel + "，低收入组财富占比" + describeChange(lowWealth, baseline.groups[0].wealthShare)
    + "，中等收入组户数占比" + describeChange(middleHouseholds, baseline.groups[2].householdShare) + "。";

  const secondSentence = comparison
    ? "与 " + comparison.label + " 同年相比，低收入组财富占比" + describeChange(lowWealth, comparison.frame.groups[0].wealthShare)
      + "，高收入组财富占比" + describeChange(highWealth, comparison.frame.groups[4].wealthShare) + "。"
    : "开启对照情景后，可比较同年差异。";

  return (
    <section className="module experiment-observation" aria-labelledby="experiment-observation-title">
      <div className="observation-heading">
        <h2 id="experiment-observation-title">实验观察</h2>
        <span className="auto-note">根据当前模拟结果自动生成</span>
      </div>
      <div id="observation-summary" className="observation-summary">
        {adjustment && <p className="adjustment-note">本次调整：{adjustment}。</p>}
        <p>{firstSentence}</p>
        <p>{secondSentence}</p>
      </div>
    </section>
  );
}
