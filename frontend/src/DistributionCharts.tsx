import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { DATA_CAPABILITY_CONFIG, quantizeDifference } from "./domain/dataCapabilities";
import { differenceText } from "./domain/differenceDisplay";
import { money, percent } from "./data";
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

// 后端明确声明净财富口径时，金额字段必须与 wealthShare 使用同一口径。
function amountWan(group: { assets: number; netWealthWan?: number | null }, frame: YearFrame) {
  if (frame.wealthBasis === "net_wealth") {
    if (typeof group.netWealthWan !== "number") throw new Error("净财富金额不可用");
    return group.netWealthWan;
  }
  return group.assets;
}
function totalWan(frame: YearFrame) {
  if (frame.wealthBasis === "net_wealth") {
    if (typeof frame.totalNetWealthWan !== "number") throw new Error("净财富总量不可用");
    return frame.totalNetWealthWan;
  }
  return frame.totalAssets;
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

function shareEffectDescription(delta: number) {
  const difference = quantizeDifference(delta, 0, DATA_CAPABILITY_CONFIG.shareDisplayStep);
  return differenceText(difference, "百分点", "words");
}

function cakeGeometry(width: number, height: number, totalWealth: number, peak: number) {
  const scale = Math.sqrt(totalWealth / peak);
  const radius = Math.min(width * .43, height * .485) * scale;
  const depth = 2 + radius * .05;
  return { x: width / 2, y: (height - depth) / 2, radius, rise: radius * .95, depth };
}

function cutAngles(frame: YearFrame, next: YearFrame, progress: number) {
  let angle = -Math.PI / 2;
  return frame.groups.map((group, index) => {
    const start = angle;
    angle += mix(group.wealthShare, next.groups[index].wealthShare, progress) * Math.PI * 2;
    return [start, angle] as const;
  });
}

function CakeCanvas({ frame, next, progress, peak, ghost, theme, interaction, label, onPoint, suspendHover }: {
  frame: YearFrame; next: YearFrame; progress: number; peak: number; ghost: boolean; theme: Theme; interaction: GroupInteraction; label: string;
  onPoint?: (point: { x: number; y: number; group: number } | null) => void;
  suspendHover: boolean;
}) {
  const { active, onHover, onPin } = interaction;
  const angles = cutAngles(frame, next, progress);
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
  const group = active === null ? null : frame.groups[active];
  const cakeLabel = (world: YearFrame, name: string) => "第 " + year + " 年" + name + (amountMode ? "各组财富金额。" : "财富占比。")
    + world.groups.map(entry => entry.label + (amountMode ? money.format(amountWan(entry, world)) + " 万元" : percent.format(entry.wealthShare))).join("，");
  const sideBySide = layout === "side";

  return (
    <article className={"module detail-panel wealth-panel" + (sideBySide ? "" : " single-cake")} data-layout={layout}>
      <div className="panel-heading">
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
            <CakeCanvas frame={frame} next={next} progress={progress} peak={peak} ghost={false} theme={theme} interaction={interaction} label={cakeLabel(frame, "政策干预情景")} onPoint={setPoint} suspendHover={playing} />
            <p className="cake-reading">{(frame.wealthBasis === "net_wealth" ? "净财富" : "总资产")}为期初的 <strong>{(totalWan(frame) / totalWan(initial)).toFixed(2)}</strong> 倍</p>
          </section>
          <div className="cake-effects" aria-label="逐组政策效果">
            <h3>政策效果 · {amountMode ? "万元" : "百分点"}</h3>
            {frame.groups.map((entry, index) => {
              const rawDelta = amountMode ? amountWan(entry, frame) - amountWan(baselineFrame.groups[index], baselineFrame)
                : (entry.wealthShare - baselineFrame.groups[index].wealthShare) * 100;
              const difference = quantizeDifference(rawDelta, 0, amountMode
                ? DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep
                : DATA_CAPABILITY_CONFIG.shareDisplayStep);
              const summary = differenceText(difference, amountMode ? "万元" : "百分点", "arrows");
              const description = differenceText(difference, amountMode ? "万元" : "百分点", "words");
              return <button key={entry.code} type="button" style={groupStyle(index, theme)} data-active={index === active} data-direction={difference.direction}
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
            <CakeCanvas frame={baselineFrame} next={baselineNext} progress={progress} peak={peak} ghost theme={theme} interaction={interaction} label={cakeLabel(baselineFrame, "基准情景")} onPoint={setPoint} suspendHover={playing} />
            <p className="cake-reading">{(baselineFrame.wealthBasis === "net_wealth" ? "净财富" : "总资产")}为期初的 <strong>{(totalWan(baselineFrame) / totalWan(initial)).toFixed(2)}</strong> 倍</p>
          </section>
        </div>
      ) : (
        <div className="wealth-body">
        <div className="cake-stage">
          <CakeCanvas frame={frame} next={next} progress={progress} peak={peak} ghost={false} theme={theme} interaction={interaction} label={cakeLabel(frame, "政策干预情景")} onPoint={setPoint} suspendHover={playing} />
          <div className="cake-reading">{(frame.wealthBasis === "net_wealth" ? "净财富" : "总资产")}为期初的 <strong>{(totalWan(frame) / totalWan(initial)).toFixed(2)}</strong> 倍</div>
        </div>
        <div id="cake-legend" className="cake-legend" aria-label={amountMode ? "五组财富金额" : "五组财富占比"}>
          {frame.groups.map((entry, index) => (
            <button key={entry.label} type="button" style={groupStyle(index, theme)} data-active={index === active} aria-pressed={index === pinned}
              onFocus={() => onHover(index)} onBlur={() => onHover(null)} onPointerEnter={() => onHover(index)}
              onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}>
              <span className="group-label"><Avatar index={index} /><span>{entry.label}</span></span>
              <span className="legend-values">
                <strong className="legend-value" key={cakeMode}>{amountMode ? (amountWan(entry, frame) / 10000).toFixed(1) + " 亿元" : percent.format(entry.wealthShare)}</strong>
                <small className="legend-baseline">基准情景 {amountMode ? (amountWan(baselineFrame.groups[index], baselineFrame) / 10000).toFixed(1) + " 亿" : percent.format(baselineFrame.groups[index].wealthShare)}</small>
              </span>
            </button>
          ))}
        </div>
        </div>
      )}
      <p id="wealth-detail" className="chart-detail">
        {group ? (() => {
          const baselineGroup = baselineFrame.groups[active!];
          const delta = (group.wealthShare - baselineGroup.wealthShare) * 100;
          const effect = shareEffectDescription(delta);
          return group.label + " · 政策干预占比 " + percent.format(group.wealthShare) + " · 基准占比 " + percent.format(baselineGroup.wealthShare)
            + " · 政策干预 " + money.format(amountWan(group, frame) / group.households * 10000) + " 元/户 · 基准 " + money.format(amountWan(baselineGroup, baselineFrame) / baselineGroup.households * 10000) + " 元/户 · 占比" + effect;
        })()
          : "整块随总资产放大，切片表示各组资产占比。"}
      </p>
      {point && (() => {
        const policyGroup = frame.groups[point.group];
        const baselineGroup = baselineFrame.groups[point.group];
        const delta = (policyGroup.wealthShare - baselineGroup.wealthShare) * 100;
        const difference = quantizeDifference(delta, 0, DATA_CAPABILITY_CONFIG.shareDisplayStep);
        return <div className="cake-hud" ref={card} role="tooltip" style={groupStyle(point.group, theme)}>
          <strong>{policyGroup.label} · 第 {year} 年</strong>
          <div className="cake-hud-row"><span>政策干预情景</span><b>{percent.format(policyGroup.wealthShare)}</b><em>{money.format(amountWan(policyGroup, frame) / policyGroup.households * 10000)} 元/户</em></div>
          <div className="cake-hud-row"><span>基准情景</span><b>{percent.format(baselineGroup.wealthShare)}</b><em>{money.format(amountWan(baselineGroup, baselineFrame) / baselineGroup.households * 10000)} 元/户</em></div>
          <div className="cake-hud-delta" data-direction={difference.direction}>政策效果 {differenceText(difference, "百分点", "arrows")}</div>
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
    const halfWidths = (year: YearFrame) => order.map(index => shareOf(year.groups[index]) / .4 * maxWidth);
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
    <article className="module detail-panel">
      <div className="panel-heading">
        <h2>收入阶层纺锤</h2>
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
                <strong>{percent.format(shareOf(entry))}</strong>
                <small>{money.format(entry.population as number)} 人 · {money.format(entry.households)} 户 · <b data-direction={rowDifference.direction}>{effectText(rowDelta)}</b></small>
              </span>
            </button>;
          })}
        </div></>}
      </div>
      <div className="chart-detail spindle-reading">
        <span className="line-key"><i />政策干预情景</span><span className="line-key ghost"><i />基准情景</span><span className="line-key dotted"><i />第 0 年</span><span>宽度按加权人口占比，户数为辅助指标</span>
        {group && populationMode && <span id="household-detail">{group.label} {money.format(group.population as number)} 人（{percent.format(shareOf(group))}）· {money.format(group.households)} 户 · 较基准情景{deltaText}</span>}
      </div>
    </article>
  );
}
