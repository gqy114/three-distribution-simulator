import { wealthLabel } from "./domain/wealth";
import { DATA_CAPABILITY_CONFIG, detectWorldCapabilities, quantizeDifference } from "./domain/dataCapabilities";
import type { DataCapabilities, QuantizedDifference } from "./domain/dataCapabilities";
import { differenceText } from "./domain/differenceDisplay";
import { isAffected, NO_POLICY_EFFECT, observationYear, referenceYear } from "./domain/timeline";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { EFFECT_METRICS, LAST_YEAR, effectPoints, metricRawDifference, metricValue, money, percent } from "./data";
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

function DifferenceCell({ difference, unit, reducedMotion }: {
  difference: QuantizedDifference | null;
  unit: "百分点" | "万元";
  reducedMotion: boolean;
}) {
  if (!difference) return <span className="pe-delta" data-direction="0">不可用</span>;
  if (difference.direction === 0) {
    return <span className="pe-delta" data-direction="0">{differenceText(difference, unit, "arrows")}</span>;
  }
  const positive = difference.direction > 0;
  return (
    <span className="pe-delta" data-direction={positive ? "1" : "-1"}>
      <span className="pe-sr">{differenceText(difference, unit, "words")}</span>
      <span aria-hidden="true">
        {positive ? "▲" : "▼"} <RollingNumber value={difference.magnitude} format={value => unit === "万元" ? money.format(value) + " 万元" : value.toFixed(1) + " 个百分点"} reducedMotion={reducedMotion} />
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
    let frame = 0;
    let latestWidth = 0;
    const observer = new ResizeObserver(entries => {
      latestWidth = entries[0].contentRect.width;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => setWidth(latestWidth));
    });
    observer.observe(node);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, []);
  const values = useMemo(() => effectPoints(frames, metric), [frames, metric]);
  const descriptor = EFFECT_METRICS.find(item => item.id === metric)!;
  const step = descriptor.kind === "totalAssets"
    ? DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep
    : DATA_CAPABILITY_CONFIG.shareDisplayStep;
  const numericValues = values.filter((value): value is number => typeof value === "number" && Number.isFinite(value));
  const maxAbs = Math.max(step, ...numericValues.map(value => Math.abs(value)));
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const xAt = (index: number) => index / LAST_YEAR * width;
  const yAt = (value: number) => SPARK_ZERO - value / maxAbs * SPARK_AMPLITUDE;
  const lineParts: string[] = [];
  const areaParts: string[] = [];
  let segment: Array<[number, number]> = [];
  let previousAvailable = false;
  const finishSegment = () => {
    if (segment.length === 0) return;
    const first = segment[0];
    const last = segment[segment.length - 1];
    areaParts.push("M" + first[0].toFixed(1) + "," + SPARK_ZERO
      + " " + segment.map(point => "L" + point[0].toFixed(1) + "," + point[1].toFixed(1)).join(" ")
      + " L" + last[0].toFixed(1) + "," + SPARK_ZERO + " Z");
    segment = [];
  };
  values.forEach((value, index) => {
    if (typeof value !== "number" || !Number.isFinite(value)) {
      previousAvailable = false;
      finishSegment();
      return;
    }
    const x = xAt(index);
    const y = yAt(value);
    lineParts.push((previousAvailable ? "L" : "M") + x.toFixed(1) + "," + y.toFixed(1));
    previousAvailable = true;
    segment.push([x, y]);
  });
  finishSegment();
  const linePath = lineParts.join(" ");
  const areaPath = areaParts.join(" ");
  const currentValue = values[year];
  const currentDifference = typeof currentValue === "number" && Number.isFinite(currentValue)
    ? quantizeDifference(currentValue, 0, step)
    : null;
  const deltaText = currentDifference === null
    ? "不可用"
    : differenceText(currentDifference, descriptor.unit, "words");
  return (
    <div className="pe-spark" ref={wrapRef}>
      <p className="pe-spark-caption">政策效果随时间 · {label}<span>单位：{descriptor.unit}</span></p>
      {numericValues.length === 0
        ? <p className="chart-unavailable" role="status">所选指标在当前模拟中不可用，未以 0 代替。</p>
        : width > 0 &&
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
            {typeof currentValue === "number" && Number.isFinite(currentValue)
              && <circle cx={xAt(year)} cy={yAt(currentValue)} r={3.5} className="pe-spark-dot" />}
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
  basis: "baseline" | "before";
  onBasis: (basis: "baseline" | "before") => void;
  onYear: (year: number) => void;
  reducedMotion: boolean;
  active: number | null;
  capabilities?: DataCapabilities;
}

export function PolicyComparison({ frames, year, intervention, basis, onBasis, onYear, reducedMotion, active, capabilities }: Props) {
  const [metric, setMetric] = useState<EffectMetric>("lowWealth");
  const dataCapabilities = capabilities ?? detectWorldCapabilities(frames);
  const mode = basis === "before" && intervention !== null ? "before" : "baseline";
  const policyActive = intervention !== null && isAffected(year, intervention);
  const currentFrame = frames.intervention[year];
  const referenceFrame = mode === "baseline"
    ? frames.baseline[year]
    : intervention !== null ? frames.intervention[referenceYear(intervention)] : null;
  const labelFor = (label: string) => label.replace("总资产", wealthLabel(frames.intervention[year]));
  const selected = EFFECT_METRICS.find(item => item.id === metric)!;
  const jumps = intervention === null ? [] : [
    { label: "政策 · 第 " + intervention + " 年末调整", short: "第 " + intervention + " 年", target: referenceYear(intervention) },
    ...[5, 10].filter(elapsed => intervention + elapsed < LAST_YEAR).map(elapsed => ({
      label: "政策后 " + elapsed + " 年", short: "+" + elapsed + " 年", target: observationYear(intervention, elapsed),
    })),
    ...(intervention < LAST_YEAR ? [{ label: "第 50 年", short: "第 50 年", target: LAST_YEAR }] : []),
  ];
  const headers = mode === "baseline"
    ? ["指标", "基准情景", "政策干预情景", "政策效果"]
    : ["指标", "实施时 · 第 " + intervention + " 年末", "当前 · 第 " + year + " 年", "变化"];
  const idleText = intervention === null
    ? "当前选择基准情景，政策始终维持干预前规则。选择 B 或 C 后可观察政策效果"
    : NO_POLICY_EFFECT;

  return (
    <section className="module pe-panel" aria-labelledby="pe-title">
      <div className="pe-heading">
        <h2 id="pe-title">政策效果总览</h2>
        <div className="segmented pe-basis" role="group" aria-label="对比口径">
          <button type="button" aria-pressed={mode === "baseline"} onClick={() => onBasis("baseline")}>与基准情景比</button>
          <button type="button" aria-pressed={mode === "before"} disabled={intervention === null}
            onClick={() => onBasis("before")}>与实施时比</button>
        </div>
        {intervention !== null &&
          <div className="pe-jumps" role="group" aria-label="观察年份快捷跳转">
            {jumps.map(jump =>
              <button key={jump.label} type="button" className="pe-jump" aria-pressed={year === jump.target}
                title={"跳到" + jump.label} aria-label={"跳到" + jump.label}
                onClick={() => onYear(jump.target)}><span className="jump-full">{jump.label}</span><span className="jump-short">{jump.short}</span></button>)}
          </div>}
      </div>
      {!policyActive ? (
        <p className="pe-idle">{idleText}</p>
      ) : (
        <>
          <table className="pe-table" style={{
            "--reference": JSON.stringify(headers[1]),
            "--current": JSON.stringify(headers[2]),
            "--difference": JSON.stringify(headers[3]),
          } as React.CSSProperties}>
            <thead>
              <tr>{headers.map(header => <th key={header} scope="col">{header}</th>)}</tr>
            </thead>
            <tbody>
              {EFFECT_METRICS.map(item => {
                const currentValue = metricValue(currentFrame, item.id);
                const referenceValue = referenceFrame ? metricValue(referenceFrame, item.id) : null;
                const rawDelta = referenceFrame ? metricRawDifference(currentFrame, referenceFrame, item.id) : null;
                const step = item.kind === "totalAssets"
                  ? DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep
                  : DATA_CAPABILITY_CONFIG.shareDisplayStep;
                const forceNoDifference = item.kind === "totalAssets" && !dataCapabilities.totalAssetsVaries && frames.intervention[year].wealthBasis !== "net_wealth";
                const difference = rawDelta === null ? null : quantizeDifference(rawDelta, 0, step, forceNoDifference);
                const formatValue = item.kind === "totalAssets"
                  ? (value: number) => money.format(value) + " 万元"
                  : percent.format;
                return (
                  <tr key={item.id} className="pe-row" tabIndex={0} aria-selected={metric === item.id}
                    data-selected={metric === item.id}
                    data-active={active !== null && item.group === active}
                    data-dimmed={active !== null && item.group !== undefined && item.group !== active}
                    onClick={() => setMetric(item.id)}
                    onKeyDown={event => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        setMetric(item.id);
                      }
                    }}>
                    <th scope="row">{labelFor(item.label)}</th>
                    <td>{referenceValue === null ? "不可用" : <RollingNumber value={referenceValue} format={formatValue} reducedMotion={reducedMotion} />}</td>
                    <td>{currentValue === null ? "不可用" : <RollingNumber value={currentValue} format={formatValue} reducedMotion={reducedMotion} />}</td>
                    <td><DifferenceCell difference={difference} unit={item.unit} reducedMotion={reducedMotion} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="pe-precision-note">
            政策效果由未舍入的原始结果相减后再显示，末位可能与表中两个情景的展示值略有差异。
          </p>
          {selected.kind === "totalAssets" && !dataCapabilities.totalAssetsVaries
            ? <p className="pe-spark-neutral">当前数据中，政策干预情景未显示家庭{wealthLabel(frames.intervention[year])}的显著总量变化。</p>
            : <EffectSparkline frames={frames} metric={selected.id} label={labelFor(selected.label)} year={year} intervention={intervention} />}
        </>
      )}
    </section>
  );
}
