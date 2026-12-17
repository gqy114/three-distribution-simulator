import { DATA_CAPABILITY_CONFIG, detectWorldCapabilities, quantizeDifference } from "./domain/dataCapabilities";
import type { DataCapabilities, QuantizedDifference } from "./domain/dataCapabilities";
import { firstAffectedYear, isAffected, NO_POLICY_EFFECT } from "./domain/timeline";
import { effectPoints, money } from "./data";
import type { WorldFrames } from "./data";

const LIMITATION = "这是教学模拟结果，取决于所选参数和模型假设。";

function shareClause(label: string, difference: QuantizedDifference) {
  if (difference.direction === 0) return label + "无差异";
  return label + (difference.direction > 0 ? "高出 " : "低出 ") + difference.magnitude.toFixed(1) + " 个百分点";
}

function totalAssetsClause(difference: QuantizedDifference) {
  if (difference.direction === 0) return "家庭总资产在当前显示精度下无差异";
  return "政策干预情景的家庭总资产比基准情景" + (difference.direction > 0 ? "高出 " : "低出 ")
    + money.format(difference.magnitude) + " 万元";
}

interface Props {
  frames: WorldFrames;
  year: number;
  intervention: number | null;
  adjustment: string | null;
  capabilities?: DataCapabilities;
}

export function ExperimentObservation({ frames, year, intervention, adjustment, capabilities }: Props) {
  const dataCapabilities = capabilities ?? detectWorldCapabilities(frames);
  const shareStep = DATA_CAPABILITY_CONFIG.shareDisplayStep;
  let sentences: string[];
  if (intervention === null || !isAffected(year, intervention)) {
    sentences = [(intervention === null ? "当前选择基准情景，政策始终维持干预前规则" : NO_POLICY_EFFECT) + "。", LIMITATION];
  } else {
    const policyFrame = frames.intervention[year];
    const baselineFrame = frames.baseline[year];
    const lowDifference = quantizeDifference(
      policyFrame.groups[0].wealthShare * 100,
      baselineFrame.groups[0].wealthShare * 100,
      shareStep,
    );
    const highDifference = quantizeDifference(
      policyFrame.groups[4].wealthShare * 100,
      baselineFrame.groups[4].wealthShare * 100,
      shareStep,
    );
    const totalDifference = dataCapabilities.totalAssetsVaries
      ? quantizeDifference(
        policyFrame.totalAssets,
        baselineFrame.totalAssets,
        DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep,
      )
      : null;
    const effectSentence = "与基准情景相比，第 " + year + " 年，"
      + shareClause("低收入组财富占比", lowDifference) + "，"
      + shareClause("高收入组财富占比", highDifference)
      + (totalDifference ? "，" + totalAssetsClause(totalDifference) : "")
      + "。";
    const series = effectPoints(frames, "lowWealth");
    const first = firstAffectedYear(intervention);
    const trendDifference = quantizeDifference(Math.abs(series[year]), Math.abs(series[first]), shareStep);
    const trendWord = trendDifference.direction === 0 ? "基本稳定"
      : trendDifference.direction > 0 ? "扩大" : "缩小";
    const trendSentence = year === first ? "第 " + first + " 年末是首个可观察政策影响的时点。"
      : "低收入组的财富占比差距较第 " + first + " 年末" + trendWord + "。";
    sentences = [effectSentence, trendSentence, LIMITATION];
  }

  return (
    <section className="module obs-panel" aria-labelledby="obs-title">
      <div className="obs-heading">
        <h2 id="obs-title">实验观察</h2>
        <span className="obs-note">根据当前模拟结果自动生成</span>
      </div>
      <div className="obs-summary">
        {adjustment && <p className="obs-adjustment" role="status">本次调整：{adjustment}。</p>}
        {sentences.map((text, index) => <p key={index}>{text}</p>)}
      </div>
    </section>
  );
}
