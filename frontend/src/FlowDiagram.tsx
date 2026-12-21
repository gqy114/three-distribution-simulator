import { isAffected } from "./domain/timeline";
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
const ZONE_RECTS = ZONE_ORDER.map((_, row) => ({ x: 0.02, y: 0.1 + row * 0.166, w: 0.27, h: 0.14 }));
const GOV_RECT = { x: 0.65, y: 0.24, w: 0.21, h: 0.2 };
const CHARITY_RECT = { x: 0.65, y: 0.67, w: 0.21, h: 0.18 };

interface Path {
  kind: FlowKind;
  from: [number, number];
  control: [number, number];
  to: [number, number];
  groups: number[];
  target: number | null;
}

const PATHS: Path[] = [
  { kind: "tax", from: [0.285, 0.15], control: [0.47, 0.13], to: [0.65, 0.29], groups: [3, 4], target: null },
  { kind: "tax", from: [0.285, 0.31], control: [0.47, 0.27], to: [0.65, 0.34], groups: [3, 4], target: null },
  { kind: "support", from: [0.65, 0.38], control: [0.49, 0.67], to: [0.29, 0.68], groups: [0, 1], target: 1 },
  { kind: "support", from: [0.65, 0.42], control: [0.49, 0.81], to: [0.29, 0.84], groups: [0, 1], target: 0 },
  { kind: "donation", from: [0.285, 0.19], control: [0.49, 0.44], to: [0.65, 0.72], groups: [4], target: null },
  { kind: "donation", from: [0.86, 0.75], control: [0.55, 0.955], to: [0.29, 0.84], groups: [4, 0], target: 0 },
];

const FLOW_LABELS: { kind: FlowKind; x: number; y: number }[] = [
  { kind: "tax", x: 0.47, y: 0.225 },
  { kind: "support", x: 0.46, y: 0.62 },
  { kind: "donation", x: 0.46, y: 0.45 },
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
  baseline?: boolean;
}

function useFlowModel(frame: YearFrame, classroom: ClassroomSettings, baseline: boolean) {
  return useMemo(() => {
    const policyOn = !baseline && classroom.scenario !== "baseline" && isAffected(frame.year, classroom.intervention);
    const donationOn = policyOn && classroom.scenario === "donation" && classroom.strength > 0 && classroom.amount > 0;
    // 粒子数量仅用于示意路径。实际流量应直接读取后端汇总。
    return { policyOn, enabled: { tax: policyOn, support: policyOn, donation: donationOn } };
  }, [baseline, frame, classroom]);
}

export function FlowDiagram({ frame, classroom, theme, reducedMotion, interaction, compact, pulseKey, baseline = false }: FlowProps) {
  const { active, onHover, onPin } = interaction;
  const model = useFlowModel(frame, classroom, baseline);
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
        const enabled = m.enabled[path.kind];
        const count = enabled ? 4 : 0;
        const related = act === null || path.groups.includes(act);
        const baseAlpha = !enabled ? 0.14 : related ? 0.9 : 0.3;
        const color = flowColor(path.kind, th);
        context.globalAlpha = baseAlpha;
        context.strokeStyle = color;
        context.lineWidth = !enabled ? 1 : 1.8;
        context.setLineDash(!enabled ? [3, 4] : []);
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
            context.arc(px, py, 2.2, 0, Math.PI * 2);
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
    <div className={"flow-diagram" + (compact ? " compact" : "")} data-policy={model.policyOn} ref={hostRef}
      data-pulse={pulseKey || undefined}>
      <canvas ref={canvas} className="flow-canvas" aria-hidden="true" />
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
      <div className="flow-hub" style={{ left: GOV_RECT.x * 100 + "%", top: GOV_RECT.y * 100 + "%", width: GOV_RECT.w * 100 + "%", height: GOV_RECT.h * 100 + "%" }}>
        <strong>政府账户</strong><span>所得税 → 社保医保</span>
      </div>
      <div className="flow-hub" style={{ left: CHARITY_RECT.x * 100 + "%", top: CHARITY_RECT.y * 100 + "%", width: CHARITY_RECT.w * 100 + "%", height: CHARITY_RECT.h * 100 + "%" }}>
        <strong>公益机构</strong><span>公益捐赠 → 支持</span>
      </div>
      {!model.policyOn && <p className="flow-idle">{classroom.scenario === "baseline" ? "基准情景：维持干预前规则" : "政策尚未影响，当前与基准情景相同"}</p>}
      <div className="flow-legend" aria-label="资金流图例">
        {(Object.keys(FLOW_META) as FlowKind[]).map(kind => (
          <span key={kind} style={{ "--flow": flowColor(kind, theme) } as CSSProperties} data-on={model.enabled[kind]}>
            <i aria-hidden="true" />{FLOW_META[kind].label}
          </span>
        ))}
      </div>
      {FLOW_LABELS.map(label => (
        <span key={label.kind} className="flow-path-label" data-kind={label.kind}
          style={{ left: label.x * 100 + "%", top: label.y * 100 + "%", "--flow": flowColor(label.kind, theme) } as CSSProperties}>
          {FLOW_META[label.kind].label}
        </span>
      ))}
      <p className="flow-note">箭头表示流向；本图不显示金额</p>
    </div>
  );
}

function ZoneDots({ frame, index, theme, active }: { frame: YearFrame; index: number; theme: Theme; active: number | null }) {
  const canvas = useCanvas((context, width, height) => {
    context.fillStyle = groupColor(index, theme);
    const count = Math.min(18, Math.max(6, Math.round(frame.groups[index].households / 40)));
    const dimmed = active !== null && index !== active;
    for (let point = 0; point < count; point++) {
      const x = scatteredPosition(point, 911 + index * 773);
      const y = scatteredPosition(point, 4301 + index * 1537);
      const base = 0.18 + (point % 4) * 0.06;
      context.globalAlpha = dimmed ? base * 0.3 : base;
      context.beginPath();
      context.arc(4 + x * (width - 8), 4 + y * (height - 8), 1.1, 0, Math.PI * 2);
      context.fill();
    }
    context.globalAlpha = 1;
  });
  return <canvas ref={canvas} className="flow-zone-dots" aria-hidden="true" />;
}
