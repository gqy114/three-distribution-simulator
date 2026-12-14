import { effectPoints, shareDifference } from "./data";
import type { WorldFrames } from "./data";

const LIMITATION = "这是教学模拟结果，取决于所选参数和模型假设。";

function shareClause(label: string, delta: number) {
  if (Math.abs(delta) < 0.05) return label + "方面两者差异很小";
  return label + (delta > 0 ? "高出 " : "低出 ") + Math.abs(delta).toFixed(1) + " 个百分点";
}

interface Props {
  frames: WorldFrames;
  year: number;
  intervention: number | null;
  adjustment: string | null;
}

export function ExperimentObservation({ frames, year, intervention, adjustment }: Props) {
  let sentences: string[];
  if (intervention === null || year < intervention) {
    sentences = ["政策尚未生效，两个世界相同。", LIMITATION];
  } else {
    const policyFrame = frames.policy[year];
    const freeFrame = frames.free[year];
    const lowDelta = shareDifference(policyFrame.groups[0].wealthShare, freeFrame.groups[0].wealthShare);
    const highDelta = shareDifference(policyFrame.groups[4].wealthShare, freeFrame.groups[4].wealthShare);
    const effectSentence = "与未干预相比，第 " + year + " 年，"
      + shareClause("低收入组财富占比", lowDelta) + "，"
      + shareClause("高收入组财富占比", highDelta) + "。";
    const series = effectPoints(frames, "lowWealth");
    const growth = Math.abs(series[year]) - Math.abs(series[intervention]);
    const trendWord = Math.abs(growth) < 0.1 ? "基本稳定" : growth > 0 ? "逐渐扩大" : "逐渐缩小";
    const trendSentence = "这一差距自第 " + intervention + " 年起" + trendWord + "。";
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
