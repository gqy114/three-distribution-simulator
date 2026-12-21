import { amountWan, totalWan, wealthLabel } from "./domain/wealth";
import { DATA_CAPABILITY_CONFIG, detectWorldCapabilities, quantizeDifference } from "./domain/dataCapabilities";
import type { DataCapabilities, QuantizedDifference } from "./domain/dataCapabilities";
import { differenceText } from "./domain/differenceDisplay";
import { firstAffectedYear, isAffected, NO_POLICY_EFFECT } from "./domain/timeline";
import { effectPoints, wealthShareUnavailableReason } from "./data";
import type { WorldFrames, FundingSeries } from "./data";

const LIMITATION = "这是教学模拟结果，取决于所选参数和模型假设。";

function shareClause(label: string, difference: QuantizedDifference | null, reason: string | null) {
  if (difference === null) return label + "不可用" + (reason ? "（" + reason + "）" : "");
  return label + differenceText(difference, "百分点", "words");
}

function totalAssetsClause(difference: QuantizedDifference) {
  if (difference.direction === 0 && !difference.belowResolution) {
    return "家庭总资产在当前显示精度下无差异";
  }
  return "政策干预情景的家庭总资产比基准情景" + differenceText(difference, "万元", "words");
}

interface Props {
  funding?: FundingSeries;
  frames: WorldFrames;
  year: number;
  intervention: number | null;
  adjustment: string | null;
  capabilities?: DataCapabilities;
}

export function ExperimentObservation({ funding, frames, year, intervention, adjustment, capabilities }: Props) {
  const dataCapabilities = capabilities ?? detectWorldCapabilities(frames);
  const shareStep = DATA_CAPABILITY_CONFIG.shareDisplayStep;
  const current = funding?.intervention[year - 1]?.government;
  const reference = funding?.baseline[year - 1]?.government;
  const policy = frames.intervention[year];
  const baseline = frames.baseline[year];
  const compare = (value?: number | null, base?: number | null) => typeof value !== "number" || typeof base !== "number"
    ? "数据不可用" : differenceText(quantizeDifference(value, base, DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep), "万元", "words");
  let sentences: string[];
  if (intervention === null || !isAffected(year, intervention)) {
    sentences = [(intervention === null ? "当前选择基准情景，政策始终维持干预前规则" : NO_POLICY_EFFECT) + "。", LIMITATION];
  } else {
    const policyFrame = frames.intervention[year];
    const baselineFrame = frames.baseline[year];
    const policyLowShare = policyFrame.groups[0].wealthShare;
    const baselineLowShare = baselineFrame.groups[0].wealthShare;
    const policyHighShare = policyFrame.groups[4].wealthShare;
    const baselineHighShare = baselineFrame.groups[4].wealthShare;
    const lowDifference = typeof policyLowShare === "number" && typeof baselineLowShare === "number"
      ? quantizeDifference(policyLowShare * 100, baselineLowShare * 100, shareStep)
      : null;
    const highDifference = typeof policyHighShare === "number" && typeof baselineHighShare === "number"
      ? quantizeDifference(policyHighShare * 100, baselineHighShare * 100, shareStep)
      : null;
    const lowReason = lowDifference === null
      ? wealthShareUnavailableReason(policyFrame, policyFrame.groups[0])
        ?? wealthShareUnavailableReason(baselineFrame, baselineFrame.groups[0])
      : null;
    const highReason = highDifference === null
      ? wealthShareUnavailableReason(policyFrame, policyFrame.groups[4])
        ?? wealthShareUnavailableReason(baselineFrame, baselineFrame.groups[4])
      : null;
    const totalDifference = dataCapabilities.totalAssetsVaries
      ? quantizeDifference(
        totalWan(policyFrame),
        totalWan(baselineFrame),
        DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep,
      )
      : null;
    const effectSentence = "与基准情景相比，第 " + year + " 年，"
      + shareClause("低收入组财富占比", lowDifference, lowReason) + "，"
      + shareClause("高收入组财富占比", highDifference, highReason)
      + (totalDifference ? "，" + totalAssetsClause(totalDifference).replace("总资产", wealthLabel(policyFrame)) : "")
      + "。";
    const series = effectPoints(frames, "lowWealth");
    const first = firstAffectedYear(intervention);
    const currentEffect = series[year];
    const firstEffect = series[first];
    const trendSentence = typeof currentEffect !== "number" || typeof firstEffect !== "number"
      ? "低收入组财富占比的时间序列不完整，无法判断较第 " + first + " 年末的变化。"
      : (() => {
          const trendDifference = quantizeDifference(Math.abs(currentEffect), Math.abs(firstEffect), shareStep);
          const trendWord = trendDifference.direction === 0 ? "基本稳定"
            : trendDifference.direction > 0 ? "扩大" : "缩小";
          return year === first ? "第 " + first + " 年末是首个可观察政策影响的时点。"
            : "低收入组的财富占比差距较第 " + first + " 年末" + trendWord + "。";
        })();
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
        {year > 0 && current && reference && <p>第 {year} 年与基准相比，所得税收入{compare(current.taxTotal, reference.taxTotal)}，
          医保实付{compare(current.medicalActualPayment, reference.medicalActualPayment)}，
          低收入组{wealthLabel(policy)}总量{compare(amountWan(policy.groups[0], policy), amountWan(baseline.groups[0], baseline))}。</p>}
        {sentences.map((text, index) => <p key={index}>{text}</p>)}
      </div>
    </section>
  );
}
