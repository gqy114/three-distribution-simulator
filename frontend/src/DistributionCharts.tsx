import { useChartSize } from "./ChartSize";
import { amountWan, totalWan, wealthLabel, populationPercent } from "./domain/wealth";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { DATA_CAPABILITY_CONFIG, quantizeDifference } from "./domain/dataCapabilities";
import { differenceText } from "./domain/differenceDisplay";
import {
  formatShare,
  hasVisualizableWealthShares,
  money,
  wealthShareUnavailableReason,
} from "./data";
import type { CompareView, GroupFrame, Theme, WorldFrames, YearFrame } from "./data";
import { groupColor, groupStyle, palette, useCanvas } from "./visuals";
import type { GroupInteraction } from "./visuals";

interface DistributionProps {
  worlds: WorldFrames;
  year: number;
  progress: number;
  layout: CompareView;
  theme: Theme;
  interaction: GroupInteraction;
  playing?: boolean;
}

function perHouseholdAmount(group: GroupFrame, frame: YearFrame) {
  if (!Number.isFinite(group.households) || group.households <= 0) return null;
  const value = amountWan(group, frame) / group.households * 10000;
  return Number.isFinite(value) ? value : null;
}

function perHouseholdText(group: GroupFrame, frame: YearFrame) {
  const value = perHouseholdAmount(group, frame);
  return value === null ? "不可用" : money.format(value) + " 元/户";
}

function wealthMultiple(frame: YearFrame, initial: YearFrame) {
  const base = totalWan(initial);
  if (!Number.isFinite(base) || base <= 0) return null;
  const value = totalWan(frame) / base;
  return Number.isFinite(value) ? value : null;
}

function shareDelta(frame: YearFrame, baselineFrame: YearFrame, index: number) {
  const current = frame.groups[index].wealthShare;
  const reference = baselineFrame.groups[index].wealthShare;
  return typeof current === "number" && typeof reference === "number"
    ? (current - reference) * 100
    : null;
}

function Avatar({ index }: { index: number }) {
  return (
    <span className="avatar" aria-hidden="true">
      <svg viewBox="0 0 48 48" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        {index === 0 && <>
          <path d="M10 41c0-6.4 5.2-9.6 14-9.6s14 3.2 14 9.6" />
          <path d="M15.6 13.2c0-5 3.7-8 8.4-8s8.4 3 8.4 8" />
          <path d="M13.4 13.4h21.2" />
          <path d="M24 5.2v4.2" />
          <path d="M17.8 13.4v2.4a6.2 6.2 0 0 0 12.4 0v-2.4" />
          <path d="M20.8 31.8l3.2 2.4 3.2-2.4" />
          <path d="M18.5 33v8M29.5 33v8" />
          <circle cx="18.5" cy="35.6" r=".9" />
          <circle cx="29.5" cy="35.6" r=".9" />
        </>}
        {index === 1 && <>
          <path d="M10 41c0-6.4 5.2-9.6 14-9.6s14 3.2 14 9.6" />
          <circle cx="24" cy="14.6" r="6.4" />
          <path d="M19.2 31.8l4.8 3.4 4.8-3.4" />
          <path d="M19.2 31.8l-2.6 3.6M28.8 31.8l2.6 3.6" />
          <path d="M21.6 33.6l1.8 4.6M26.4 33.6l-1.8 4.6" />
          <rect x="20.6" y="38.2" width="6.8" height="4.4" rx=".8" />
          <path d="M22.2 40.4h3.6" />
        </>}
        {index === 2 && <>
          <path d="M10 41c0-6.4 5.2-9.6 14-9.6s14 3.2 14 9.6" />
          <circle cx="24" cy="14.8" r="6.4" />
          <path d="M20.6 31.8l3.4 1.8-2 2.8M27.4 31.8l-3.4 1.8 2 2.8" />
          <path d="M24 33.6v7.4" />
          <path d="M16.4 32.6c1.6 2.8 1.8 5.2 1.3 8.4M31.6 32.6c-1.6 2.8-1.8 5.2-1.3 8.4" />
          <path d="M9.6 36.4c-1.9 1-2.8 2.7-2.6 4.6h3" />
        </>}
        {index === 3 && <>
          <path d="M9.6 41c0-6 4.8-9.2 12.8-9.2 3.5 0 6.4.6 8.6 1.9" />
          <circle cx="22.4" cy="14.6" r="6.2" />
          <path d="M16.4 12.2c.6-3.9 3-6 6-6s5.4 2.1 6 6" />
          <path d="M19.4 31.8l3 2.2 3-2.2" />
          <path d="M22.4 34v3.2" />
          <rect x="31" y="33.6" width="12.6" height="8" rx="1" />
          <path d="M35.1 33.6v-2.2h4.4v2.2" />
          <path d="M31 37.4h12.6" />
        </>}
        {index === 4 && <>
          <path d="M10 41c0-6.4 5.2-9.6 14-9.6s14 3.2 14 9.6" />
          <circle cx="24" cy="14.2" r="6.4" />
          <path d="M17.8 31.6l6.2 4.6-3.4 2.4M30.2 31.6l-6.2 4.6 3.4 2.4" />
          <path d="M24 33.4l2.2 2.2-2.2 7-2.2-7z" />
          <path d="M31.2 37.8h3" />
        </>}
      </svg>
    </span>
  );
}

export function YearChip({ year }: { year: number }) {
  return <span className="year-chip" data-year>第 {year} 年</span>;
}

function mix(from: number, to: number, progress: number) {
  return from + (to - from) * progress;
}

function effectText(delta: number) {
  const difference = quantizeDifference(delta, 0, DATA_CAPABILITY_CONFIG.shareDisplayStep);
  return differenceText(difference, "百分点", "arrows");
}

function shareEffectDescription(delta: number | null) {
  if (delta === null) return "不可用";
  const difference = quantizeDifference(delta, 0, DATA_CAPABILITY_CONFIG.shareDisplayStep);
  return differenceText(difference, "百分点", "words");
}

function cakeGeometry(width: number, height: number, totalWealth: number, peak: number) {
  const scale = peak > 0 && totalWealth > 0 ? Math.sqrt(totalWealth / peak) : 0;
  const radius = Math.min(width * .43, height * .485) * scale;
  const depth = 2 + radius * .05;
  return { x: width / 2, y: (height - depth) / 2, radius, rise: radius * .95, depth };
}

function cutAngles(frame: YearFrame, next: YearFrame, progress: number): Array<readonly [number, number]> | null {
  if (!hasVisualizableWealthShares(frame)) return null;
  if (progress > 0 && !hasVisualizableWealthShares(next)) return null;
  let angle = -Math.PI / 2;
  return frame.groups.map((group, index) => {
    const start = angle;
    const nextShare = progress > 0 ? next.groups[index].wealthShare as number : group.wealthShare as number;
    angle += mix(group.wealthShare as number, nextShare, progress) * Math.PI * 2;
    return [start, angle] as const;
  });
}

function CakeCanvas({ frame, next, progress, peak, ghost, theme, interaction, label, angles, onPoint, suspendHover }: {
  frame: YearFrame; next: YearFrame; progress: number; peak: number; ghost: boolean; theme: Theme; interaction: GroupInteraction; label: string;
  angles: Array<readonly [number, number]>;
  onPoint?: (point: { x: number; y: number; group: number } | null) => void;
  suspendHover: boolean;
}) {
  const { active, onHover, onPin } = interaction;
  const displayWealth = mix(totalWan(frame), totalWan(next), progress);
  const canvas = useCanvas((context, width, height) => {
    const colors = palette[theme];
    const { x, y, radius, rise, depth } = cakeGeometry(width, height, displayWealth, peak);
    context.beginPath();
    context.ellipse(x, y + depth + 1, radius * 1.06, rise * 1.02, 0, 0, Math.PI * 2);
    context.fillStyle = theme === "console" ? "#050e1c99" : "#c2d2e680";
    context.fill();
    context.strokeStyle = colors.grid;
    context.lineWidth = 1;
    context.stroke();

    const slices = angles.map(([start, end], index) => {
      const center = (start + end) / 2;
      const offset = active === index ? 7 : 0;
      return {
        start, end, index, cx: x + Math.cos(center) * offset, cy: y + Math.sin(center) * offset * .68,
        alpha: active === null || index === active ? 1 : .45,
      };
    });

    for (const slice of slices) {
      const { start, end, cx, cy, index, alpha } = slice;
      const low = Math.max(0, start);
      const high = Math.min(Math.PI, end);
      context.globalAlpha = alpha * (ghost ? .55 : 1);
      context.beginPath();
      if (low < high) {
        context.ellipse(cx, cy, radius, rise, 0, low, high);
        context.lineTo(cx + radius * Math.cos(high), cy + depth + rise * Math.sin(high));
        context.ellipse(cx, cy + depth, radius, rise, 0, high, low, true);
        context.closePath();
        context.fillStyle = groupColor(index, theme);
        context.fill();
        context.fillStyle = "#07122573";
        context.fill();
        context.beginPath();
        context.ellipse(cx, cy + depth * .54, radius, rise, 0, low, high);
        context.strokeStyle = "#e8f4fa95";
        context.lineWidth = Math.max(1, depth * .16);
        context.stroke();
      }
    }

    for (const slice of slices) {
      const { start, end, cx, cy, index, alpha } = slice;
      context.globalAlpha = alpha * (ghost ? .5 : 1);
      context.beginPath();
      context.moveTo(cx, cy);
      context.ellipse(cx, cy, radius, rise, 0, start, end);
      context.closePath();
      const glaze = context.createLinearGradient(0, cy - rise, 0, cy + rise);
      glaze.addColorStop(0, groupColor(index, theme) + (ghost ? "55" : "b5"));
      glaze.addColorStop(1, groupColor(index, theme) + (ghost ? "88" : ""));
      context.fillStyle = glaze;
      if (index === active) {
        context.shadowBlur = 18;
        context.shadowColor = groupColor(index, theme);
      }
      context.fill();
      context.shadowBlur = 0;
      context.strokeStyle = ghost ? groupColor(index, theme) : colors.background;
      context.lineWidth = ghost ? 1.4 : 2;
      if (ghost) context.setLineDash([5, 4]);
      context.stroke();
      context.setLineDash([]);
    }
    context.globalAlpha = 1;
  });

  function pointedGroup(event: PointerEvent<HTMLCanvasElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const geometry = cakeGeometry(box.width, box.height, displayWealth, peak);
    const x = (event.clientX - box.left - geometry.x) / geometry.radius;
    const y = (event.clientY - box.top - geometry.y) / geometry.rise;
    if (Math.hypot(x, y) > (active === null ? 1 : 1.15)) return null;
    const raw = Math.atan2(y, x);
    const angle = raw < -Math.PI / 2 ? raw + Math.PI * 2 : raw;
    const index = angles.findIndex(([start, end]) => angle >= start && angle < end);
    return index < 0 ? null : index;
  }

  return <canvas ref={canvas} className="cake" role="img" aria-label={label}
    onPointerMove={event => {
      if (suspendHover) return;
      const index = pointedGroup(event);
      onHover(index);
      onPoint?.(index === null ? null : { x: event.clientX, y: event.clientY, group: index });
    }}
    onPointerLeave={() => { onHover(null); onPoint?.(null); }}
    onPointerDown={event => { if (suspendHover) return; const index = pointedGroup(event); if (index !== null) onPin(index); }} />;
}

export function WealthChart({ worlds, year, progress, layout, theme, interaction, playing = false }: DistributionProps) {
  const chartSize = useChartSize("财富蛋糕");
  const { active, pinned, onHover, onPin } = interaction;
  const [cakeMode, setCakeMode] = useState<"share" | "amount">("share");
  const [point, setPoint] = useState<{ x: number; y: number; group: number } | null>(null);
  const card = useRef<HTMLDivElement>(null);
  const dismissHover = useCallback(() => {
    setPoint(null);
    onHover(null);
  }, [onHover]);
  useLayoutEffect(() => {
    if (!point || !card.current) return;
    const place = () => {
      if (!card.current) return;
      const { width, height } = card.current.getBoundingClientRect();
      const clamp = (value: number, limit: number) => Math.max(8, Math.min(value, limit - 8));
      const roomRight = window.innerWidth - point.x >= width + 22;
      const roomLeft = point.x >= width + 22;
      const left = roomRight ? point.x + 14 : roomLeft ? point.x - width - 14 : point.x - width / 2;
      const top = roomRight || roomLeft ? point.y - height / 2
        : point.y >= height + 22 ? point.y - height - 14 : point.y + 14;
      card.current.style.left = clamp(left, window.innerWidth - width) + "px";
      card.current.style.top = clamp(top, window.innerHeight - height) + "px";
    };
    place();
    let frame = 0;
    const schedulePlace = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(place);
    };
    const observer = new ResizeObserver(schedulePlace);
    observer.observe(card.current);
    window.addEventListener("resize", schedulePlace);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", schedulePlace);
    };
  }, [point]);
  useEffect(() => {
    dismissHover();
  }, [dismissHover, layout, playing, worlds, year]);
  useEffect(() => {
    if (!point) return;
    const clearWhenOutside = () => dismissHover();
    window.addEventListener("blur", clearWhenOutside);
    document.documentElement.addEventListener("pointerleave", clearWhenOutside);
    return () => {
      window.removeEventListener("blur", clearWhenOutside);
      document.documentElement.removeEventListener("pointerleave", clearWhenOutside);
    };
  }, [dismissHover, point]);
  const amountMode = cakeMode === "amount";
  const frames = worlds.intervention;
  const frame = frames[year];
  const next = frames[Math.min(year + 1, 50)];
  const baselineFrame = worlds.baseline[year];
  const baselineNext = worlds.baseline[Math.min(year + 1, 50)];
  const initial = frames[0];
  // 两个蛋糕共用同一财富口径的缩放基准。
  const peak = Math.max(...frames.map(totalWan), ...worlds.baseline.map(totalWan));
  const policyAngles = cutAngles(frame, next, progress);
  const baselineAngles = cutAngles(baselineFrame, baselineNext, progress);
  const policyShareReason = policyAngles === null
    ? wealthShareUnavailableReason(frame)
      ?? (progress > 0 ? wealthShareUnavailableReason(next) : null)
      ?? "当前净财富占比不足以绘制财富分配图"
    : null;
  const baselineShareReason = baselineAngles === null
    ? wealthShareUnavailableReason(baselineFrame)
      ?? (progress > 0 ? wealthShareUnavailableReason(baselineNext) : null)
      ?? "当前净财富占比不足以绘制财富分配图"
    : null;
  const group = active === null ? null : frame.groups[active];
  const policyMultiple = wealthMultiple(frame, initial);
  const baselineMultiple = wealthMultiple(baselineFrame, initial);
  const cakeLabel = (world: YearFrame, name: string) => "第 " + year + " 年" + name + wealthLabel(world) + (amountMode ? "各组金额。" : "占比。")
    + world.groups.map(entry => entry.label + (amountMode ? money.format(amountWan(entry, world)) + " 万元" : formatShare(entry.wealthShare))).join("，");
  const sideBySide = layout === "side";

  return (
    <article data-size={chartSize.size} className={"module detail-panel wealth-panel" + (sideBySide ? "" : " single-cake")} data-layout={layout}>
      <div className="panel-heading">
        {chartSize.buttons}
        <div className="heading-left">
          <h2>财富分配蛋糕</h2>
          <YearChip year={frame.year} />
        </div>
        <div className="segmented" role="group" aria-label="蛋糕图读数方式">
          <button type="button" data-cake-mode="amount" aria-pressed={amountMode} onClick={() => setCakeMode("amount")}>金额</button>
          <button type="button" data-cake-mode="share" aria-pressed={!amountMode} onClick={() => setCakeMode("share")}>占比</button>
        </div>
      </div>
      <p className="chart-question" key={cakeMode}>{amountMode ? "各阶层拥有多少财富？" : "各阶层占社会总财富的多少？"}</p>
      {sideBySide ? (
        <div className="wealth-pair">
          <section className="cake-world" data-world="intervention" aria-label="政策干预情景的财富蛋糕">
            <h3 className="world-tag"><i aria-hidden="true" />政策干预情景</h3>
            {policyAngles
              ? <CakeCanvas frame={frame} next={next} progress={progress} peak={peak} ghost={false} theme={theme}
                  interaction={interaction} label={cakeLabel(frame, "政策干预情景")} angles={policyAngles}
                  onPoint={setPoint} suspendHover={playing} />
              : <p className="chart-unavailable" role="status">当前财富占比不可用：{policyShareReason}。金额、人口、税收与时间轴仍可查看。</p>}
            <p className="cake-reading">{(frame.wealthBasis === "net_wealth" ? "净财富" : "总资产")}{
              policyMultiple === null
                ? "期初倍数不可用"
                : <>为期初的 <strong>{policyMultiple.toFixed(2)}</strong> 倍</>
            }</p>
          </section>
          <div className="cake-effects" aria-label="逐组政策效果">
            <h3>政策效果 · {amountMode ? "万元" : "百分点"}</h3>
            {frame.groups.map((entry, index) => {
              const rawDelta = amountMode
                ? amountWan(entry, frame) - amountWan(baselineFrame.groups[index], baselineFrame)
                : shareDelta(frame, baselineFrame, index);
              const difference = rawDelta === null ? null : quantizeDifference(rawDelta, 0, amountMode
                ? DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep
                : DATA_CAPABILITY_CONFIG.shareDisplayStep);
              const summary = difference === null ? "不可用" : differenceText(difference, amountMode ? "万元" : "百分点", "arrows");
              const description = difference === null ? "不可用" : differenceText(difference, amountMode ? "万元" : "百分点", "words");
              return <button key={entry.code} type="button" style={groupStyle(index, theme)} data-active={index === active} data-direction={difference?.direction ?? 0}
                aria-pressed={index === pinned} onFocus={() => onHover(index)} onBlur={() => onHover(null)}
                onPointerEnter={() => onHover(index)} onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}
                title={entry.label + " 政策效果 " + description}>
                <Avatar index={index} />
                <span className="effect-group">
                  <span>{entry.label}</span>
                  <strong>{summary}</strong>
                </span>
              </button>;
            })}
          </div>
          <section className="cake-world" data-world="baseline" aria-label="基准情景的财富蛋糕">
            <h3 className="world-tag"><i aria-hidden="true" />基准情景</h3>
            {baselineAngles
              ? <CakeCanvas frame={baselineFrame} next={baselineNext} progress={progress} peak={peak} ghost theme={theme}
                  interaction={interaction} label={cakeLabel(baselineFrame, "基准情景")} angles={baselineAngles}
                  onPoint={setPoint} suspendHover={playing} />
              : <p className="chart-unavailable" role="status">当前财富占比不可用：{baselineShareReason}。</p>}
            <p className="cake-reading">{(baselineFrame.wealthBasis === "net_wealth" ? "净财富" : "总资产")}{
              baselineMultiple === null
                ? "期初倍数不可用"
                : <>为期初的 <strong>{baselineMultiple.toFixed(2)}</strong> 倍</>
            }</p>
          </section>
        </div>
      ) : (
        <div className="wealth-body">
        <div className="cake-stage">
          {policyAngles
            ? <CakeCanvas frame={frame} next={next} progress={progress} peak={peak} ghost={false} theme={theme}
                interaction={interaction} label={cakeLabel(frame, "政策干预情景")} angles={policyAngles}
                onPoint={setPoint} suspendHover={playing} />
            : <p className="chart-unavailable" role="status">当前财富占比不可用：{policyShareReason}。金额、人口、税收与时间轴仍可查看。</p>}
          <div className="cake-reading">{(frame.wealthBasis === "net_wealth" ? "净财富" : "总资产")}{
            policyMultiple === null
              ? "期初倍数不可用"
              : <>为期初的 <strong>{policyMultiple.toFixed(2)}</strong> 倍</>
          }</div>
        </div>
        <div id="cake-legend" className="cake-legend" aria-label={amountMode ? "五组财富金额" : "五组财富占比"}>
          {frame.groups.map((entry, index) => (
            <button key={entry.label} type="button" style={groupStyle(index, theme)} data-active={index === active} aria-pressed={index === pinned}
              onFocus={() => onHover(index)} onBlur={() => onHover(null)} onPointerEnter={() => onHover(index)}
              onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}>
              <span className="group-label"><Avatar index={index} /><span>{entry.label}</span></span>
              <span className="legend-values">
                <strong className="legend-value" key={cakeMode}>{amountMode ? (amountWan(entry, frame) / 10000).toFixed(1) + " 亿元" : formatShare(entry.wealthShare)}</strong>
                <small className="legend-baseline">基准情景 {amountMode ? (amountWan(baselineFrame.groups[index], baselineFrame) / 10000).toFixed(1) + " 亿" : formatShare(baselineFrame.groups[index].wealthShare)}</small>
              </span>
            </button>
          ))}
        </div>
        </div>
      )}
      <p id="wealth-detail" className="chart-detail">
        {group ? (() => {
          const baselineGroup = baselineFrame.groups[active!];
          const delta = shareDelta(frame, baselineFrame, active!);
          const effect = shareEffectDescription(delta);
          const unavailableReason = typeof group.wealthShare === "number" && typeof baselineGroup.wealthShare === "number"
            ? null
            : wealthShareUnavailableReason(frame, group) ?? wealthShareUnavailableReason(baselineFrame, baselineGroup);
          return group.label + " · 政策干预占比 " + formatShare(group.wealthShare) + " · 基准占比 " + formatShare(baselineGroup.wealthShare)
            + " · 政策干预 " + perHouseholdText(group, frame) + " · 基准 " + perHouseholdText(baselineGroup, baselineFrame)
            + " · 占比政策效果 " + effect + (unavailableReason ? " · 原因：" + unavailableReason : "");
        })()
          : policyAngles ? "整块随" + wealthLabel(frame) + "放大，切片表示各组占比。" : "当前财富占比不可用；金额、人口、税收与时间轴仍可查看。"}
      </p>
      {point && policyAngles && baselineAngles && (() => {
        const policyGroup = frame.groups[point.group];
        const baselineGroup = baselineFrame.groups[point.group];
        const delta = amountMode
          ? amountWan(policyGroup, frame) - amountWan(baselineGroup, baselineFrame)
          : shareDelta(frame, baselineFrame, point.group);
        const difference = delta === null ? null : quantizeDifference(delta, 0, amountMode ? DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep : DATA_CAPABILITY_CONFIG.shareDisplayStep);
        return <div className="cake-hud" ref={card} role="tooltip" style={groupStyle(point.group, theme)}>
          <strong>{policyGroup.label} · 第 {year} 年</strong>
          <div className="cake-hud-row"><span>政策干预情景</span><b>{amountMode ? money.format(amountWan(policyGroup, frame)) + " 万元" : formatShare(policyGroup.wealthShare)}</b><em>{perHouseholdText(policyGroup, frame)}</em></div>
          <div className="cake-hud-row"><span>基准情景</span><b>{amountMode ? money.format(amountWan(baselineGroup, baselineFrame)) + " 万元" : formatShare(baselineGroup.wealthShare)}</b><em>{perHouseholdText(baselineGroup, baselineFrame)}</em></div>
          <div className="cake-hud-delta" data-direction={difference?.direction ?? 0}>政策效果 {difference === null ? "不可用"
            : differenceText(difference, amountMode ? "万元" : "百分点", "arrows")}</div>
        </div>;
      })()}
    </article>
  );
}

function outline(context: CanvasRenderingContext2D, widths: number[], center: number, height: number) {
  const knots = [{ y: 0, halfWidth: 0 }, ...widths.map((halfWidth, index) => ({ y: (index + .5) * height / 5, halfWidth })), { y: height, halfWidth: 0 }];
  context.beginPath();
  context.moveTo(center, 0);
  for (let index = 1; index < knots.length; index++) {
    const previous = knots[index - 1], next = knots[index];
    const middle = (previous.y + next.y) / 2;
    context.bezierCurveTo(center + previous.halfWidth, middle, center + next.halfWidth, middle, center + next.halfWidth, next.y);
  }
  for (let index = knots.length - 2; index >= 0; index--) {
    const previous = knots[index + 1], next = knots[index];
    const middle = (previous.y + next.y) / 2;
    context.bezierCurveTo(center - previous.halfWidth, middle, center - next.halfWidth, middle, center - next.halfWidth, next.y);
  }
  context.closePath();
}

export function HouseholdChart({ worlds, year, progress, theme, interaction }: DistributionProps) {
  const chartSize = useChartSize("人口结构");
  const { active, pinned, onHover, onPin } = interaction;
  const order = [4, 3, 2, 1, 0];
  const frames = worlds.intervention;
  const frame = frames[year];
  const next = frames[Math.min(year + 1, 50)];
  const baselineFrame = worlds.baseline[year];
  const baselineNext = worlds.baseline[Math.min(year + 1, 50)];
  const initial = frames[0];
  const group = active === null ? null : frame.groups[active];
  const populationMode = [frame, next, baselineFrame, baselineNext, initial].every(snapshot =>
    snapshot.groups.every(group =>
      typeof group.population === "number"
      && typeof group.populationShare === "number"
      && group.populationAvailable === true
      && group.populationShareAvailable === true,
    ),
  );
  const populationUnavailable = !populationMode;
  const shareOf = (group: GroupFrame) => {
    if (typeof group.populationShare !== "number") throw new Error("人口占比不可用");
    return group.populationShare;
  };
  const delta = active === null || populationUnavailable
    ? null
    : (shareOf(frame.groups[active]) - shareOf(baselineFrame.groups[active])) * 100;
  const deltaText = delta === null ? "" : shareEffectDescription(delta);
  const canvas = useCanvas((context, width, height) => {
    if (populationUnavailable) return;
    const colors = palette[theme];
    const center = width / 2;
    const maxWidth = center * .92;
    // 五组和对照轮廓按相同比例绘制，超过 40% 时统一扩大量程。
    const range = Math.max(.4, ...[frame, next, baselineFrame, baselineNext, initial].flatMap(f => f.groups.map(shareOf)));
    const halfWidths = (year: YearFrame) => order.map(index => shareOf(year.groups[index]) / range * maxWidth);
    const laterWidths = halfWidths(next);
    const currentWidths = halfWidths(frame).map((width, index) => mix(width, laterWidths[index], progress));
    const baselineWidths = halfWidths(baselineFrame).map((width, index) => mix(width, halfWidths(baselineNext)[index], progress));
    context.strokeStyle = colors.grid;
    context.beginPath();
    context.moveTo(center, 0);
    context.lineTo(center, height);
    context.stroke();
    context.save();
    outline(context, currentWidths, center, height);
    context.clip();
    for (const [row, index] of order.entries()) {
      const top = row * height / 5;
      context.globalAlpha = active === null || index === active ? 1 : .55;
      const fill = context.createLinearGradient(0, 0, width, 0);
      const color = groupColor(index, theme);
      fill.addColorStop(0, color);
      fill.addColorStop(.5, color + (theme === "console" ? "72" : "80"));
      fill.addColorStop(1, color);
      context.fillStyle = fill;
      context.fillRect(0, top, width, height / 5 + .5);
      context.fillStyle = colors.background;
      context.fillRect(0, top, width, 1);
    }
    context.restore();
    // 政策干预情景与基准情景之间的差异区域：政策路径更宽为绿、更窄为玫红。
    for (const [row] of order.entries()) {
      const top = row * height / 5;
      const wider = currentWidths[row] >= baselineWidths[row];
      const outer = wider ? currentWidths : baselineWidths;
      const inner = wider ? baselineWidths : currentWidths;
      context.save();
      context.beginPath();
      context.rect(0, top, width, height / 5);
      context.clip();
      context.beginPath();
      const knots = (widths: number[], reverse: boolean) => {
        const points = [{ y: 0, halfWidth: 0 }, ...widths.map((halfWidth, index) => ({ y: (index + .5) * height / 5, halfWidth })), { y: height, halfWidth: 0 }];
        const list = reverse ? [...points].reverse() : points;
        if (!reverse) context.moveTo(center, 0);
        else context.lineTo(center - list[0].halfWidth, list[0].y);
        for (let index = 1; index < list.length; index++) {
          const previous = list[index - 1], next = list[index];
          const middle = (previous.y + next.y) / 2;
          const side = reverse ? -1 : 1;
          context.bezierCurveTo(center + side * previous.halfWidth, middle, center + side * next.halfWidth, middle, center + side * next.halfWidth, next.y);
        }
      };
      knots(outer, false);
      knots(outer, true);
      context.closePath();
      context.moveTo(center, 0);
      knots(inner, false);
      knots(inner, true);
      context.closePath();
      context.fillStyle = wider ? colors.positive : colors.negative;
      context.globalAlpha = .3;
      context.fill("evenodd");
      context.restore();
    }
    context.globalAlpha = 1;
    context.strokeStyle = colors.line;
    context.globalAlpha = .7;
    context.lineWidth = 1;
    outline(context, currentWidths, center, height);
    context.stroke();
    context.globalAlpha = 1;
    // 基准情景：群体色虚线轮廓。
    context.strokeStyle = colors.ghost;
    context.lineWidth = 1.4;
    context.setLineDash([4, 4]);
    outline(context, baselineWidths, center, height);
    context.stroke();
    // 第 0 年参照：浅灰点线。
    context.globalAlpha = .6;
    context.lineWidth = 1;
    context.setLineDash([1.5, 3.5]);
    outline(context, halfWidths(initial), center, height);
    context.stroke();
    context.setLineDash([]);
    context.globalAlpha = 1;
  });

  return (
    <article data-size={chartSize.size} className="module detail-panel">
      <div className="panel-heading">
        {chartSize.buttons}
        <h2>收入阶层人口结构</h2>
        <YearChip year={frame.year} />
      </div>
      <div className="spindle-stage" id="spindle">
        {populationUnavailable
          ? <p className="chart-unavailable" role="status">当前年份没有可用的人口数据，未以家庭户数替代人口占比。</p>
          : <><canvas ref={canvas} aria-hidden="true" />
        <div className="spindle-labels" aria-label="五个收入组的加权人口与占比，附家庭户数">
          {order.map(index => {
            const entry = frame.groups[index];
            const rowDelta = (shareOf(entry) - shareOf(baselineFrame.groups[index])) * 100;
            const rowDifference = quantizeDifference(rowDelta, 0, DATA_CAPABILITY_CONFIG.shareDisplayStep);
            return <button key={entry.label} type="button" style={groupStyle(index, theme)} data-active={index === active} aria-pressed={index === pinned}
              onFocus={() => onHover(index)} onBlur={() => onHover(null)} onPointerEnter={() => onHover(index)}
              onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}>
              <span>{entry.label}</span>
              <span className="spindle-value">
                <strong>{populationPercent(entry)}</strong>
                <small>{money.format(entry.population as number)} 人 · {money.format(entry.households)} 户 · <b data-direction={rowDifference.direction}>{effectText(rowDelta)}</b></small>
              </span>
            </button>;
          })}
        </div></>}
      </div>
      <div className="chart-detail spindle-reading">
        <span className="line-key"><i />政策干预情景</span><span className="line-key ghost"><i />基准情景</span><span className="line-key dotted"><i />第 0 年</span><span>宽度按加权人口占比，户数为辅助指标</span>
        {group && populationMode && <span id="household-detail">{group.label} {money.format(group.population as number)} 人 · {money.format(group.households)} 户 · 较基准情景{deltaText} · 人口占比 {populationPercent(group)} · 户数占比 {(group.householdShare * 100).toFixed(2)}%</span>}
      </div>
    </article>
  );
}
