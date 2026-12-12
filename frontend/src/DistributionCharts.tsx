import type { PointerEvent } from "react";
import { GROUPS, money, percent, shareDifference } from "./data";
import type { Theme, YearFrame } from "./data";
import { groupColor, groupStyle, palette, useCanvas } from "./visuals";
import type { GroupInteraction } from "./visuals";

interface DistributionProps {
  frame: YearFrame;
  initial: YearFrame;
  theme: Theme;
  interaction: GroupInteraction;
}

function Avatar({ index }: { index: number }) {
  return (
    <span className="avatar" aria-hidden="true">
      <svg viewBox="0 0 48 48" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 41c0-6.2 4.9-9.4 12-9.4s12 3.2 12 9.4" />
        {index === 0 && <>
          <circle cx="24" cy="15.5" r="6.6" />
          <path d="M21 28.6l3-2.2 3 2.2" />
        </>}
        {index === 1 && <>
          <circle cx="24" cy="15.5" r="6.6" />
          <rect x="16.8" y="13.2" width="6" height="4.6" rx="1" />
          <rect x="25.2" y="13.2" width="6" height="4.6" rx="1" />
          <path d="M22.8 15.5h2.4" />
          <path d="M33.6 26.6l-3.4 14.4" />
        </>}
        {index === 2 && <>
          <circle cx="24" cy="16.2" r="6.2" />
          <path d="M17.2 12.6c1.1-4.2 3.6-6 6.8-6s5.7 1.8 6.8 6" />
          <path d="M14.6 12.8h18.8" />
          <path d="M24 27.2l2.2 2.6-2.2 7-2.2-7z" />
        </>}
        {index === 3 && <>
          <circle cx="24" cy="15.5" r="6.6" />
          <path d="M16.2 18.6c-1.6-7.2 2.4-10.8 7.8-10.8s9.4 3.6 7.8 10.8" />
          <path d="M16.2 15.4v6.4M31.8 15.4v6.4" />
          <circle cx="34.6" cy="21.6" r="1.5" />
          <path d="M21 28.6l3-2.2 3 2.2" />
        </>}
        {index === 4 && <>
          <circle cx="24" cy="17.6" r="6.4" />
          <path d="M18.4 9.6V6.4h11.2v3.2" />
          <path d="M15.2 9.8h17.6" />
          <path d="M20.4 28.4l3.6-2.4 3.6 2.4-1.8 5.6h-3.6z" />
        </>}
      </svg>
    </span>
  );
}

export function YearChip({ year }: { year: number }) {
  return <span className="year-chip" data-year>第 {year} 年</span>;
}

function cakeGeometry(width: number, height: number, frame: YearFrame, peak: number) {
  const scale = Math.sqrt(frame.totalAssets / peak);
  const radius = Math.min(width * .45, height * .7) * scale;
  return { x: width / 2, y: height * .42, radius, rise: radius * .68, depth: 3 + radius * .095 };
}

function cutAngles(frame: YearFrame) {
  let angle = -Math.PI / 2;
  return frame.groups.map(group => {
    const start = angle;
    angle += group.wealthShare * Math.PI * 2;
    return [start, angle] as const;
  });
}

export function WealthChart({ frame, initial, peak, theme, interaction }: DistributionProps & { peak: number }) {
  const { active, pinned, onHover, onPin } = interaction;
  const group = active === null ? null : frame.groups[active];
  const angles = cutAngles(frame);
  const canvas = useCanvas((context, width, height) => {
    const colors = palette[theme];
    const { x, y, radius, rise, depth } = cakeGeometry(width, height, frame, peak);
    context.beginPath();
    context.ellipse(x, y + depth + 2, radius * 1.14, rise * 1.04, 0, 0, Math.PI * 2);
    context.fillStyle = theme === "console" ? "#050e1c99" : "#c2d2e680";
    context.fill();
    context.strokeStyle = colors.grid;
    context.lineWidth = 1;
    context.stroke();

    const slices = angles.map(([start, end], index) => {
      const center = (start + end) / 2;
      const offset = active === index ? 11 : 0;
      return {
        start, end, index, cx: x + Math.cos(center) * offset, cy: y + Math.sin(center) * offset * .68,
        alpha: active === null || index === active ? 1 : .63,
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
      context.fill();
      context.strokeStyle = colors.background;
      context.lineWidth = 2;
      context.stroke();
    }
    context.globalAlpha = 1;
  });

  function pointedGroup(event: PointerEvent<HTMLCanvasElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const geometry = cakeGeometry(box.width, box.height, frame, peak);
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
        <div><p className="module-label">02 / WEALTH SHARE</p><h2>财富分配蛋糕</h2></div>
        <YearChip year={frame.year} />
      </div>
      <div className="wealth-body">
        <div className="cake-stage">
          <canvas ref={canvas} id="cake" className="cake" role="img" aria-label={"第 " + frame.year + " 年财富占比。 " + frame.groups.map(entry => entry.label + percent.format(entry.wealthShare)).join("，")}
            onPointerMove={event => onHover(pointedGroup(event))} onPointerLeave={() => onHover(null)}
            onPointerDown={event => { const index = pointedGroup(event); if (index !== null) onPin(index); }} />
          <div className="cake-reading">总资产为期初的 <strong>{(frame.totalAssets / initial.totalAssets).toFixed(2)}</strong> 倍</div>
        </div>
        <div id="cake-legend" className="cake-legend" aria-label="五组资产占比">
          {frame.groups.map((entry, index) => (
            <button key={entry.label} type="button" style={groupStyle(index, theme)} data-active={index === active} aria-pressed={index === pinned}
              onFocus={() => onHover(index)} onBlur={() => onHover(null)} onPointerEnter={() => onHover(index)}
              onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}>
              <span className="group-label"><Avatar index={index} /><span>{entry.label}</span></span>
              <strong>{percent.format(entry.wealthShare)}</strong>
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

export function HouseholdChart({ frame, initial, theme, interaction }: DistributionProps) {
  const { active, pinned, onHover, onPin } = interaction;
  const order = [4, 3, 2, 1, 0];
  const group = active === null ? null : frame.groups[active];
  const delta = active === null ? 0 : shareDifference(frame.groups[active].householdShare, initial.groups[active].householdShare);
  const canvas = useCanvas((context, width, height) => {
    const colors = palette[theme];
    const center = width / 2;
    const maxWidth = center * .92;
    const halfWidths = (year: YearFrame) => order.map(index => year.groups[index].householdShare / .4 * maxWidth);
    context.strokeStyle = colors.grid;
    context.beginPath();
    context.moveTo(center, 0);
    context.lineTo(center, height);
    context.stroke();
    context.save();
    outline(context, halfWidths(frame), center, height);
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
    outline(context, halfWidths(frame), center, height);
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
        <div><p className="module-label">03 / HOUSEHOLD MIX</p><h2>收入阶层纺锤</h2></div>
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
        <span className="line-key"><i />当前</span><span className="line-key ghost"><i />第 0 年</span><span>按家庭户数</span>
        {group && <span id="household-detail">{group.label} {money.format(group.households)} 户 · 较期初 {delta > 0 ? "+" : ""}{delta.toFixed(1)} 个百分点</span>}
      </div>
    </article>
  );
}
