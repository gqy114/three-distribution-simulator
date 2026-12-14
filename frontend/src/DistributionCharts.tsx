import { useState } from "react";
import type { PointerEvent } from "react";
import { GROUPS, money, percent, shareDifference } from "./data";
import type { Theme, YearFrame } from "./data";
import { groupColor, groupStyle, palette, useCanvas } from "./visuals";
import type { GroupInteraction } from "./visuals";

interface DistributionProps {
  frame: YearFrame;
  next: YearFrame;
  progress: number;
  initial: YearFrame;
  theme: Theme;
  interaction: GroupInteraction;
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

function cakeGeometry(width: number, height: number, totalAssets: number, peak: number) {
  const scale = Math.sqrt(totalAssets / peak);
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

export function WealthChart({ frame, next, progress, initial, peak, theme, interaction }: DistributionProps & { peak: number }) {
  const { active, pinned, onHover, onPin } = interaction;
  const [cakeMode, setCakeMode] = useState<"share" | "amount">("share");
  const amountMode = cakeMode === "amount";
  const group = active === null ? null : frame.groups[active];
  const angles = cutAngles(frame, next, progress);
  const displayAssets = mix(frame.totalAssets, next.totalAssets, progress);
  const canvas = useCanvas((context, width, height) => {
    const colors = palette[theme];
    const { x, y, radius, rise, depth } = cakeGeometry(width, height, displayAssets, peak);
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
      context.globalAlpha = alpha;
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
      context.globalAlpha = alpha;
      context.beginPath();
      context.moveTo(cx, cy);
      context.ellipse(cx, cy, radius, rise, 0, start, end);
      context.closePath();
      const glaze = context.createLinearGradient(0, cy - rise, 0, cy + rise);
      glaze.addColorStop(0, groupColor(index, theme) + "b5");
      glaze.addColorStop(1, groupColor(index, theme));
      context.fillStyle = glaze;
      if (index === active) {
        context.shadowBlur = 18;
        context.shadowColor = groupColor(index, theme);
      }
      context.fill();
      context.shadowBlur = 0;
      context.strokeStyle = colors.background;
      context.lineWidth = 2;
      context.stroke();
    }
    context.globalAlpha = 1;
  });

  function pointedGroup(event: PointerEvent<HTMLCanvasElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const geometry = cakeGeometry(box.width, box.height, displayAssets, peak);
    const x = (event.clientX - box.left - geometry.x) / geometry.radius;
    const y = (event.clientY - box.top - geometry.y) / geometry.rise;
    // Leave a small tolerance so a slice stays highlighted when it moves outwards.
    if (Math.hypot(x, y) > (active === null ? 1 : 1.15)) return null;
    const raw = Math.atan2(y, x);
    const angle = raw < -Math.PI / 2 ? raw + Math.PI * 2 : raw;
    const index = angles.findIndex(([start, end]) => angle >= start && angle < end);
    return index < 0 ? null : index;
  }

  return (
    <article className="module detail-panel wealth-panel">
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
      <div className="wealth-body">
        <div className="cake-stage">
          <canvas ref={canvas} id="cake" className="cake" role="img" aria-label={"第 " + frame.year + " 年" + (amountMode ? "各组资产金额。" : "财富占比。") + frame.groups.map(entry => entry.label + (amountMode ? money.format(entry.assets) + " 万元" : percent.format(entry.wealthShare))).join("，")}
            onPointerMove={event => onHover(pointedGroup(event))} onPointerLeave={() => onHover(null)}
            onPointerDown={event => { const index = pointedGroup(event); if (index !== null) onPin(index); }} />
          <div className="cake-reading">总资产为期初的 <strong>{(frame.totalAssets / initial.totalAssets).toFixed(2)}</strong> 倍</div>
        </div>
        <div id="cake-legend" className="cake-legend" aria-label={amountMode ? "五组资产金额" : "五组资产占比"}>
          {frame.groups.map((entry, index) => (
            <button key={entry.label} type="button" style={groupStyle(index, theme)} data-active={index === active} aria-pressed={index === pinned}
              onFocus={() => onHover(index)} onBlur={() => onHover(null)} onPointerEnter={() => onHover(index)}
              onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}>
              <span className="group-label"><Avatar index={index} /><span>{entry.label}</span></span>
              <strong className="legend-value" key={cakeMode}>{amountMode ? (entry.assets / 10000).toFixed(1) + " 亿元" : percent.format(entry.wealthShare)}</strong>
            </button>
          ))}
        </div>
      </div>
      <p id="wealth-detail" className="chart-detail">
        {group ? group.label + " · " + money.format(group.assets) + " 万元 · " + money.format(group.assets / group.households * 10000) + " 元/户"
          : "整块随总资产放大，切片表示各组资产占比。"}
      </p>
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

export function HouseholdChart({ frame, next, progress, initial, theme, interaction }: DistributionProps) {
  const { active, pinned, onHover, onPin } = interaction;
  const order = [4, 3, 2, 1, 0];
  const group = active === null ? null : frame.groups[active];
  const delta = active === null ? 0 : shareDifference(frame.groups[active].householdShare, initial.groups[active].householdShare);
  const deltaText = delta === 0 ? "持平" : (delta > 0 ? "+" : "−") + Math.abs(delta).toFixed(1) + " 个百分点";
  const canvas = useCanvas((context, width, height) => {
    const colors = palette[theme];
    const center = width / 2;
    const maxWidth = center * .92;
    const halfWidths = (year: YearFrame) => order.map(index => year.groups[index].householdShare / .4 * maxWidth);
    const laterWidths = halfWidths(next);
    const currentWidths = halfWidths(frame).map((width, index) => mix(width, laterWidths[index], progress));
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
    context.strokeStyle = colors.line;
    context.globalAlpha = .7;
    context.lineWidth = 1;
    outline(context, currentWidths, center, height);
    context.stroke();
    context.globalAlpha = 1;
    context.strokeStyle = colors.ghost;
    context.setLineDash([4, 4]);
    outline(context, halfWidths(initial), center, height);
    context.stroke();
    context.setLineDash([]);
  });

  return (
    <article className="module detail-panel">
      <div className="panel-heading">
        <h2>收入阶层纺锤</h2>
        <YearChip year={frame.year} />
      </div>
      <div className="spindle-stage" id="spindle">
        <canvas ref={canvas} aria-hidden="true" />
        <div className="spindle-labels" aria-label="五个收入组的家庭户数与占比">
          {order.map(index => {
            const entry = frame.groups[index];
            return <button key={entry.label} type="button" style={groupStyle(index, theme)} data-active={index === active} aria-pressed={index === pinned}
              onFocus={() => onHover(index)} onBlur={() => onHover(null)} onPointerEnter={() => onHover(index)}
              onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}>
              <span>{entry.label}</span>
              <span className="spindle-value"><strong>{percent.format(entry.householdShare)}</strong><small>{money.format(entry.households)} 户</small></span>
            </button>;
          })}
        </div>
      </div>
      <div className="chart-detail spindle-reading">
        <span className="line-key"><i />当前</span><span className="line-key ghost"><i />第 0 年</span><span>宽度按家庭户数占比</span>
        {group && <span id="household-detail">{group.label} {money.format(group.households)} 户 · {percent.format(group.householdShare)} · 较第 0 年 {deltaText}</span>}
      </div>
    </article>
  );
}
