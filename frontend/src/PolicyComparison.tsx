import { useEffect, useRef, useState } from "react";
import { percent, shareDifference } from "./data";
import type { YearFrame } from "./data";

interface Metric {
  key: string;
  label: string;
  value: (frame: YearFrame) => number;
}

const METRICS: Metric[] = [
  { key: "low-wealth", label: "低收入组财富占比", value: frame => frame.groups[0].wealthShare },
  { key: "high-wealth", label: "高收入组财富占比", value: frame => frame.groups[4].wealthShare },
  { key: "middle-households", label: "中等收入组户数占比", value: frame => frame.groups[2].householdShare },
  { key: "low-households", label: "低收入组户数占比", value: frame => frame.groups[0].householdShare },
];

function AnimatedPercent({ value, reducedMotion }: { value: number; reducedMotion: boolean }) {
  const [display, setDisplay] = useState(value);
  const fromRef = useRef(value);
  useEffect(() => {
    if (reducedMotion) {
      fromRef.current = value;
      setDisplay(value);
      return;
    }
    const from = fromRef.current;
    const start = performance.now();
    let animation = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / 360);
      const eased = 1 - Math.pow(1 - t, 3);
      const next = from + (value - from) * eased;
      setDisplay(next);
      if (t < 1) animation = requestAnimationFrame(step);
      else fromRef.current = value;
    };
    animation = requestAnimationFrame(step);
    return () => cancelAnimationFrame(animation);
  }, [value, reducedMotion]);
  return <span className="rolling-value">{percent.format(display)}</span>;
}

function Delta({ delta }: { delta: number }) {
  if (delta === 0) return <span className="delta" data-direction="0">持平</span>;
  return (
    <span className="delta" data-direction={delta > 0 ? "1" : "-1"}>
      {delta > 0 ? "▲" : "▼"} {Math.abs(delta).toFixed(1)} 个百分点
    </span>
  );
}

interface Props {
  frame: YearFrame;
  before: YearFrame | null;
  intervention: number | null;
  comparison: { label: string; frame: YearFrame } | null;
  reducedMotion: boolean;
}

export function PolicyComparison({ frame, before, intervention, comparison, reducedMotion }: Props) {
  const [compareMode, setCompareMode] = useState(false);
  const active = intervention !== null && before !== null && frame.year >= intervention;
  const reference = compareMode && comparison ? comparison.frame : before;
  const referenceLabel = compareMode && comparison ? comparison.label + " 同年" : "政策前一年";

  return (
    <section className="module policy-comparison" aria-labelledby="policy-comparison-title">
      <div className="panel-heading">
        <h2 id="policy-comparison-title">政策前后对比</h2>
        {comparison && (
          <button type="button" className="compare-toggle" aria-pressed={compareMode}
            onClick={() => setCompareMode(current => !current)}
            title="切换为与对照情景同年比较">
            {compareMode ? "与对照同年" : "与政策前"}
          </button>
        )}
      </div>
      {!active ? (
        <p className="comparison-idle">政策尚未生效</p>
      ) : (
        <table className="comparison-table">
          <thead>
            <tr><th>指标</th><th>{referenceLabel}</th><th>当前 · 第 {frame.year} 年</th><th>变化</th></tr>
          </thead>
          <tbody>
            {METRICS.map(metric => {
              const current = metric.value(frame);
              const base = reference ? metric.value(reference) : current;
              const delta = shareDifference(current, base);
              return (
                <tr key={metric.key}>
                  <th scope="row">{metric.label}</th>
                  <td>{reference ? percent.format(base) : "—"}</td>
                  <td><AnimatedPercent value={current} reducedMotion={reducedMotion} /></td>
                  <td><Delta delta={delta} /></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}
