import { useEffect, useId, useMemo, useRef, useState } from "react";
import { EFFECT_METRICS, LAST_YEAR, effectPoints, metricValue, percent, shareDifference } from "./data";
import type { EffectMetric, WorldFrames } from "./data";

function RollingNumber({ value, format, reducedMotion }: {
  value: number;
  format: (value: number) => string;
  reducedMotion: boolean;
}) {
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
      fromRef.current = next;
      setDisplay(next);
      if (t < 1) animation = requestAnimationFrame(step);
      else fromRef.current = value;
    };
    animation = requestAnimationFrame(step);
    return () => cancelAnimationFrame(animation);
  }, [value, reducedMotion]);
  return <span className="pe-rolling">{format(display)}</span>;
}

function EffectDelta({ delta, reducedMotion }: { delta: number | null; reducedMotion: boolean }) {
  if (delta === null) return <span className="pe-delta" data-direction="0">—</span>;
  if (Math.abs(delta) < 0.05) return <span className="pe-delta" data-direction="0">≈ 持平</span>;
  const positive = delta > 0;
  return (
    <span className="pe-delta" data-direction={positive ? "1" : "-1"}>
      <span className="pe-sr">{(positive ? "高出 " : "低出 ") + Math.abs(delta).toFixed(1) + " 个百分点"}</span>
      <span aria-hidden="true">
        {positive ? "▲" : "▼"} <RollingNumber value={Math.abs(delta)} format={value => value.toFixed(1)} reducedMotion={reducedMotion} /> 个百分点
      </span>
    </span>
  );
}

const SPARK_HEIGHT = 48;
const SPARK_PLOT_BOTTOM = 40;
const SPARK_ZERO = 20;
const SPARK_AMPLITUDE = 16;

function EffectSparkline({ frames, metric, label, year, intervention }: {
  frames: WorldFrames;
  metric: EffectMetric;
  label: string;
  year: number;
  intervention: number;
}) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const node = wrapRef.current;
    if (!node) return;
    const observer = new ResizeObserver(entries => setWidth(entries[0].contentRect.width));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  const values = useMemo(() => effectPoints(frames, metric), [frames, metric]);
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const maxAbs = Math.max(0.1, ...values.map(value => Math.abs(value)));
  const xAt = (index: number) => index / LAST_YEAR * width;
  const yAt = (value: number) => SPARK_ZERO - value / maxAbs * SPARK_AMPLITUDE;
  const linePath = values.map((value, index) =>
    (index === 0 ? "M" : "L") + xAt(index).toFixed(1) + "," + yAt(value).toFixed(1)).join(" ");
  const areaPath = "M0," + SPARK_ZERO + " "
    + values.map((value, index) => "L" + xAt(index).toFixed(1) + "," + yAt(value).toFixed(1)).join(" ")
    + " L" + width.toFixed(1) + "," + SPARK_ZERO + " Z";
  const currentDelta = values[year];
  const deltaText = Math.abs(currentDelta) < 0.05
    ? "基本持平"
    : (currentDelta > 0 ? "高出 " : "低出 ") + Math.abs(currentDelta).toFixed(1) + " 个百分点";
  return (
    <div className="pe-spark" ref={wrapRef}>
      <p className="pe-spark-caption">政策效果随时间 · {label}<span>单位：个百分点</span></p>
      {width > 0 &&
        <svg width={width} height={SPARK_HEIGHT} role="img"
          aria-label={"政策效果随时间折线，" + label + "，横轴第 0 年到第 50 年，第 " + year + " 年" + deltaText}>
          <defs>
            <clipPath id={uid + "pos"}><rect x={0} y={0} width={width} height={SPARK_ZERO} /></clipPath>
            <clipPath id={uid + "neg"}><rect x={0} y={SPARK_ZERO} width={width} height={SPARK_PLOT_BOTTOM - SPARK_ZERO} /></clipPath>
          </defs>
          <svg x={0} y={0} width={width} height={SPARK_PLOT_BOTTOM} viewBox={`0 0 ${width} ${SPARK_PLOT_BOTTOM}`} overflow="hidden">
            <path d={areaPath} clipPath={"url(#" + uid + "pos)"} className="pe-spark-area" data-direction="1" />
            <path d={areaPath} clipPath={"url(#" + uid + "neg)"} className="pe-spark-area" data-direction="-1" />
            <line x1={0} y1={SPARK_ZERO} x2={width} y2={SPARK_ZERO} className="pe-spark-zero" />
            <path d={linePath} clipPath={"url(#" + uid + "pos)"} className="pe-spark-line" data-direction="1" />
            <path d={linePath} clipPath={"url(#" + uid + "neg)"} className="pe-spark-line" data-direction="-1" />
            <line x1={xAt(intervention)} y1={0} x2={xAt(intervention)} y2={SPARK_PLOT_BOTTOM} className="pe-spark-policy" />
            <line x1={xAt(year)} y1={0} x2={xAt(year)} y2={SPARK_PLOT_BOTTOM} className="pe-spark-cursor" />
            <circle cx={xAt(year)} cy={yAt(currentDelta)} r={3.5} className="pe-spark-dot" />
          </svg>
          <text x={2} y={SPARK_HEIGHT - 3} className="pe-spark-axis">第 0 年</text>
          <text x={width - 2} y={SPARK_HEIGHT - 3} textAnchor="end" className="pe-spark-axis">第 50 年</text>
        </svg>}
    </div>
  );
}

interface Props {
  frames: WorldFrames;
  year: number;
  intervention: number | null;
  basis: "free" | "before";
  onBasis: (basis: "free" | "before") => void;
  onYear: (year: number) => void;
  reducedMotion: boolean;
  active: number | null;
  adjustment: string | null;
}

export function PolicyComparison({ frames, year, intervention, basis, onBasis, onYear, reducedMotion, active, adjustment }: Props) {
  const [metric, setMetric] = useState<EffectMetric>("lowWealth");
  const mode = basis === "before" && intervention !== null ? "before" : "free";
  const policyActive = intervention !== null && year >= intervention;
  const currentFrame = frames.policy[year];
  const referenceFrame = mode === "free"
    ? frames.free[year]
    : intervention !== null && intervention > 0 ? frames.policy[intervention - 1] : null;
  const selected = EFFECT_METRICS.find(item => item.id === metric)!;
  const jumps = intervention === null ? [] : [
    { label: "政策第 " + intervention + " 年", short: "第 " + intervention + " 年", target: intervention },
    { label: "政策后 5 年", short: "+5 年", target: Math.min(intervention + 5, LAST_YEAR) },
    { label: "政策后 10 年", short: "+10 年", target: Math.min(intervention + 10, LAST_YEAR) },
    { label: "第 50 年", short: "第 50 年", target: LAST_YEAR },
  ];
  const headers = mode === "free"
    ? ["指标", "未干预", "干预", "政策效果"]
    : ["指标", "政策前一年", "当前 · 第 " + year + " 年", "变化"];
  const idleText = intervention === null
    ? "当前政策为无政策，两个世界相同。选择 B 或 C 后可观察政策效果"
    : "政策尚未生效，两个世界相同";

  return (
    <section className="module pe-panel" aria-labelledby="pe-title">
      <div className="pe-heading">
        <h2 id="pe-title">政策效果总览</h2>
        <div className="segmented pe-basis" role="group" aria-label="对比口径">
          <button type="button" aria-pressed={mode === "free"} onClick={() => onBasis("free")}>与未干预比</button>
          <button type="button" aria-pressed={mode === "before"} disabled={intervention === null}
            onClick={() => onBasis("before")}>与政策前比</button>
        </div>
        {intervention !== null &&
          <div className="pe-jumps" role="group" aria-label="观察年份快捷跳转">
            {jumps.map(jump =>
              <button key={jump.label} type="button" className="pe-jump" aria-pressed={year === jump.target}
                title={"跳到" + jump.label} aria-label={"跳到" + jump.label}
                onClick={() => onYear(jump.target)}><span className="jump-full">{jump.label}</span><span className="jump-short">{jump.short}</span></button>)}
          </div>}
      </div>
      {adjustment && <p className="pe-adjustment" role="status">本次调整：{adjustment}。</p>}
      {!policyActive ? (
        <p className="pe-idle">{idleText}</p>
      ) : (
        <>
          <table className="pe-table">
            <thead>
              <tr>{headers.map(header => <th key={header} scope="col">{header}</th>)}</tr>
            </thead>
            <tbody>
              {EFFECT_METRICS.map(item => {
                const currentValue = metricValue(currentFrame, item.id);
                const referenceValue = referenceFrame ? metricValue(referenceFrame, item.id) : null;
                const delta = referenceValue === null ? null : shareDifference(currentValue, referenceValue);
                return (
                  <tr key={item.id} className="pe-row" tabIndex={0} aria-selected={metric === item.id}
                    data-selected={metric === item.id}
                    data-active={active !== null && item.group === active}
                    data-dimmed={active !== null && item.group !== active}
                    onClick={() => setMetric(item.id)}
                    onKeyDown={event => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        setMetric(item.id);
                      }
                    }}>
                    <th scope="row">{item.label}</th>
                    <td>{referenceValue === null ? "—" : <RollingNumber value={referenceValue} format={percent.format} reducedMotion={reducedMotion} />}</td>
                    <td><RollingNumber value={currentValue} format={percent.format} reducedMotion={reducedMotion} /></td>
                    <td><EffectDelta delta={delta} reducedMotion={reducedMotion} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <EffectSparkline frames={frames} metric={metric} label={selected.label} year={year} intervention={intervention} />
        </>
      )}
    </section>
  );
}
