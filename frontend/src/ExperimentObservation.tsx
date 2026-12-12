import { percent, shareDifference } from "./data";
import type { YearFrame } from "./data";

function shareChange(current: number, reference: number) {
  const delta = shareDifference(current, reference);
  if (delta === 0) return "持平";
  const direction = delta > 0 ? "上升" : "下降";
  return direction + Math.abs(delta).toFixed(1) + " 个百分点";
}

export function ExperimentObservation({ frame, initial, comparison }: {
  frame: YearFrame;
  initial: YearFrame;
  comparison: { label: string; frame: YearFrame } | null;
}) {
  const middleShare = frame.groups[2].householdShare;
  const highShare = frame.groups[4].wealthShare;
  const lowShare = frame.groups[0].wealthShare;
  const atStart = frame.year === initial.year;

  return (
    <section className="module experiment-observation" aria-labelledby="experiment-observation-title">
      <div className="panel-heading">
        <h2 id="experiment-observation-title">实验观察</h2>
        <span className="year-chip" data-year>第 {frame.year} 年</span>
      </div>
      <p className="helper">根据教学模拟数据自动生成</p>
      <div id="observation-summary" className="observation-summary">
        <p>{atStart ? "第 0 年的期初读数为" : "较第 0 年，"}中等收入组户数占比 <strong>{percent.format(middleShare)}</strong>{!atStart && "（" + shareChange(middleShare, initial.groups[2].householdShare) + "）"}，高收入组资产占比 <strong>{percent.format(highShare)}</strong>{!atStart && "（" + shareChange(highShare, initial.groups[4].wealthShare) + "）"}。</p>
        {comparison && (
          <p>低收入组资产占比为 <strong>{percent.format(lowShare)}</strong>，与 {comparison.label} 同年的 <strong>{percent.format(comparison.frame.groups[0].wealthShare)}</strong> 相比，{shareChange(lowShare, comparison.frame.groups[0].wealthShare)}。</p>
        )}
      </div>
    </section>
  );
}
