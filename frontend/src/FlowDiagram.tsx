import { useEffect, useMemo, useRef } from "react";
import type { CSSProperties } from "react";
import { money } from "./data";
import type { ClassroomSettings, Theme, YearFrame } from "./data";
import { groupColor, groupStyle, useCanvas } from "./visuals";
import type { GroupInteraction } from "./visuals";

type FlowKind = "tax" | "support" | "donation";

const FLOW_META: Record<FlowKind, { label: string; console: string; projection: string }> = {
  tax: { label: "所得税", console: "#f2e7cf", projection: "#8a6a1f" },
  support: { label: "社保医保支持", console: "#8fc7ff", projection: "#1f6fb2" },
  donation: { label: "公益捐赠", console: "#5fe3c0", projection: "#0c7a5e" },
};

const ZONE_ORDER = [4, 3, 2, 1, 0];
const ZONE_RECTS = ZONE_ORDER.map((_, row) => ({ x: 0.012, y: 0.03 + row * 0.188, w: 0.286, h: 0.168 }));
const GOV_RECT = { x: 0.6, y: 0.16, w: 0.17, h: 0.2 };
const CHARITY_RECT = { x: 0.6, y: 0.62, w: 0.17, h: 0.2 };

interface Path {
  kind: FlowKind;
  from: [number, number];
  control: [number, number];
  to: [number, number];
  groups: number[];
  target: number | null;
}

const PATHS: Path[] = [
  { kind: "tax", from: [0.3, 0.114], control: [0.46, 0.1], to: [0.6, 0.22], groups: [3, 4], target: null },
  { kind: "tax", from: [0.3, 0.302], control: [0.46, 0.28], to: [0.6, 0.28], groups: [3, 4], target: null },
  { kind: "support", from: [0.6, 0.32], control: [0.46, 0.5], to: [0.3, 0.678], groups: [0, 1], target: 1 },
  { kind: "support", from: [0.6, 0.36], control: [0.44, 0.72], to: [0.3, 0.866], groups: [0, 1], target: 0 },
  { kind: "donation", from: [0.3, 0.114], control: [0.46, 0.42], to: [0.6, 0.7], groups: [4], target: null },
  { kind: "donation", from: [0.77, 0.72], control: [0.9, 0.9], to: [0.3, 0.866], groups: [4, 0], target: 0 },
];

function pointOn(path: Path, t: number, width: number, height: number): [number, number] {
  const u = 1 - t;
  const x = u * u * path.from[0] + 2 * u * t * path.control[0] + t * t * path.to[0];
  const y = u * u * path.from[1] + 2 * u * t * path.control[1] + t * t * path.to[1];
  return [x * width, y * height];
}

function scatteredPosition(point: number, seed: number) {
  let value = Math.imul(point + 1, 0x9e3779b1) ^ seed;
  value = Math.imul(value ^ (value >>> 16), 0x21f0aaad);
  value = Math.imul(value ^ (value >>> 15), 0x735a2d97);
  return ((value ^ (value >>> 15)) >>> 0) / 4294967296;
}

function flowColor(kind: FlowKind, theme: Theme) {
  return theme === "console" ? FLOW_META[kind].console : FLOW_META[kind].projection;
}

interface FlowProps {
  frame: YearFrame;
  classroom: ClassroomSettings;
  theme: Theme;
  reducedMotion: boolean;
  interaction: GroupInteraction;
  compact?: boolean;
  pulseKey?: string | null;
  free?: boolean;
}

function useFlowModel(frame: YearFrame, classroom: ClassroomSettings) {
  return useMemo(() => {
    const policyOn = classroom.scenario !== "baseline" && frame.year >= classroom.intervention;
    const yearsActive = Math.max(0, frame.year - classroom.intervention + 1);
    const activation = 1 - Math.exp(-yearsActive / 11);
    const donationIntensity = classroom.scenario === "donation"
      ? classroom.strength / 100 * (1 - Math.exp(-classroom.amount / 6500))
      : 0;
    const highAssets = frame.groups[4].assets;
    const taxScale = policyOn ? highAssets * 0.2 * activation : 0;
    const supportScale = policyOn ? highAssets * 0.16 * activation : 0;
    const donationScale = policyOn ? highAssets * donationIntensity * activation : 0;
    const peak = Math.max(taxScale, supportScale, donationScale, 1);
    const count = (scale: number) => scale <= 0 ? 0 : Math.max(2, Math.round(scale / peak * 12));
    return {
      policyOn,
      scales: { tax: taxScale, support: supportScale, donation: donationScale },
      counts: { tax: count(taxScale), support: count(supportScale), donation: count(donationScale) },
    };
  }, [frame, classroom]);
}

export function FlowDiagram({ frame, classroom, theme, reducedMotion, interaction, compact, pulseKey, free }: FlowProps) {
  const { active, onHover, onPin } = interaction;
  const model = useFlowModel(frame, free ? { ...classroom, scenario: "baseline" } : classroom);
  const hostRef = useRef<HTMLDivElement>(null);
  const stateRef = useRef({ model, active, theme, reducedMotion, compact });
  stateRef.current = { model, active, theme, reducedMotion, compact };

  const canvas = useRef<HTMLCanvasElement>(null);

  const paintRef = useRef<((now: number) => void) | null>(null);
  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const context = element.getContext("2d");
    if (!context) return;
    let animation = 0;
    const start = performance.now();
    const draw = (now: number) => {
      const { model: m, active: act, theme: th, reducedMotion: rm } = stateRef.current;
      const width = element.clientWidth;
      const height = element.clientHeight;
      const scale = Math.min(2, devicePixelRatio || 1);
      if (element.width !== Math.round(width * scale)) element.width = Math.round(width * scale);
      if (element.height !== Math.round(height * scale)) element.height = Math.round(height * scale);
      context.setTransform(scale, 0, 0, scale, 0, 0);
      context.clearRect(0, 0, width, height);
      const elapsed = (now - start) / 1000;
      for (const path of PATHS) {
        const count = m.counts[path.kind];
        const scaleValue = m.scales[path.kind];
        const related = act === null || path.groups.includes(act);
        const baseAlpha = scaleValue <= 0 ? 0.14 : related ? 0.9 : 0.3;
        const color = flowColor(path.kind, th);
        context.globalAlpha = baseAlpha;
        context.strokeStyle = color;
        context.lineWidth = scaleValue <= 0 ? 1 : 1.6;
        context.setLineDash(scaleValue <= 0 ? [3, 4] : []);
        context.beginPath();
        context.moveTo(path.from[0] * width, path.from[1] * height);
        context.quadraticCurveTo(path.control[0] * width, path.control[1] * height, path.to[0] * width, path.to[1] * height);
        context.stroke();
        context.setLineDash([]);
        const [tx, ty] = pointOn(path, 0.96, width, height);
        const [bx, by] = pointOn(path, 0.86, width, height);
        const angle = Math.atan2(ty - by, tx - bx);
        context.fillStyle = color;
        context.beginPath();
        context.moveTo(tx, ty);
        context.lineTo(tx - 8 * Math.cos(angle - 0.4), ty - 8 * Math.sin(angle - 0.4));
        context.lineTo(tx - 8 * Math.cos(angle + 0.4), ty - 8 * Math.sin(angle + 0.4));
        context.closePath();
        context.fill();
        if (count > 0 && !rm) {
          context.fillStyle = color;
          for (let i = 0; i < count; i++) {
            const t = (elapsed * 0.32 + i / count) % 1;
            const [px, py] = pointOn(path, t, width, height);
            context.globalAlpha = baseAlpha * (0.5 + 0.5 * Math.sin(t * Math.PI));
            context.beginPath();
            context.arc(px, py, 2.4, 0, Math.PI * 2);
            context.fill();
            if (path.target !== null && t > 0.9) {
              const zone = ZONE_RECTS[ZONE_ORDER.indexOf(path.target)];
              context.globalAlpha = baseAlpha * (t - 0.9) * 6;
              context.strokeStyle = color;
              context.lineWidth = 2;
              context.strokeRect(zone.x * width, zone.y * height, zone.w * width, zone.h * height);
            }
          }
        }
      }
      context.globalAlpha = 1;
      if (!rm) animation = requestAnimationFrame(draw);
    };
    paintRef.current = draw;
    animation = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(animation); paintRef.current = null; };
  }, [canvas, reducedMotion, compact]);

  useEffect(() => {
    if (reducedMotion) paintRef.current?.(performance.now());
  }, [frame, classroom, active, theme, reducedMotion]);

  const zoneDim = (index: number) => active !== null && index !== active;

  return (
    <div className={"flow-diagram" + (compact ? " compact" : "") + (free ? " free-world" : "")} data-policy={model.policyOn} ref={hostRef}
      data-pulse={free ? undefined : pulseKey || undefined}>
      {!free && <canvas ref={canvas} className="flow-canvas" aria-hidden="true" />}
      {ZONE_ORDER.map((index, row) => {
        const rect = ZONE_RECTS[row];
        const entry = frame.groups[index];
        return (
          <button key={index} type="button" className="flow-zone" style={{
            left: rect.x * 100 + "%", top: rect.y * 100 + "%", width: rect.w * 100 + "%", height: rect.h * 100 + "%",
            ...groupStyle(index, theme),
          } as CSSProperties} data-active={active === index} data-dim={zoneDim(index)}
            aria-pressed={interaction.pinned === index}
            onPointerEnter={() => onHover(index)} onPointerLeave={() => onHover(null)}
            onFocus={() => onHover(index)} onBlur={() => onHover(null)} onClick={() => onPin(index)}>
            <span className="flow-zone-label">{entry.label}</span>
            <span className="flow-zone-count">{money.format(entry.households)} 户</span>
            <ZoneDots frame={frame} index={index} theme={theme} active={active} />
          </button>
        );
      })}
      {!free && <div className="flow-hub" style={{ left: GOV_RECT.x * 100 + "%", top: GOV_RECT.y * 100 + "%", width: GOV_RECT.w * 100 + "%", height: GOV_RECT.h * 100 + "%" }}>
        <strong>政府账户</strong><span>所得税 · 社保医保</span>
      </div>}
      {!free && <div className="flow-hub" style={{ left: CHARITY_RECT.x * 100 + "%", top: CHARITY_RECT.y * 100 + "%", width: CHARITY_RECT.w * 100 + "%", height: CHARITY_RECT.h * 100 + "%" }}>
        <strong>公益机构</strong><span>公益捐赠</span>
      </div>}
      {free ? <p className="flow-idle">无政策资金流</p> : !model.policyOn && <p className="flow-idle">政策尚未生效</p>}
      {!free && <div className="flow-legend" aria-label="资金流图例">
        {(Object.keys(FLOW_META) as FlowKind[]).map(kind => (
          <span key={kind} style={{ "--flow": flowColor(kind, theme) } as CSSProperties} data-on={model.scales[kind] > 0}>
            <i aria-hidden="true" />{FLOW_META[kind].label}
          </span>
        ))}
      </div>}
      {!free && <p className="flow-note">流向示意；粒子数量不代表金额</p>}
    </div>
  );
}

function ZoneDots({ frame, index, theme, active }: { frame: YearFrame; index: number; theme: Theme; active: number | null }) {
  const canvas = useCanvas((context, width, height) => {
    context.fillStyle = groupColor(index, theme);
    const count = frame.groups[index].households;
    const dimmed = active !== null && index !== active;
    for (let point = 0; point < count; point++) {
      const x = scatteredPosition(point, 911 + index * 773);
      const y = scatteredPosition(point, 4301 + index * 1537);
      const base = 0.3 + (point % 5) * 0.12;
      context.globalAlpha = dimmed ? base * 0.3 : base;
      context.fillRect(2 + x * (width - 4), 2 + y * (height - 4), 1.6, 1.6);
    }
    context.globalAlpha = 1;
  });
  return <canvas ref={canvas} className="flow-zone-dots" aria-hidden="true" />;
}
