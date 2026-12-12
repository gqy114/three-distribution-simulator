import type { CSSProperties } from "react";
import { STAGES } from "./data";
import type { ClassroomSettings, Theme, YearFrame } from "./data";
import { groupColor, useCanvas } from "./visuals";

interface Props {
  frame: YearFrame;
  classroom: ClassroomSettings;
  stage: number;
  theme: Theme;
  reducedMotion: boolean;
  onStage: (stage: number) => void;
}

function scatteredPosition(point: number, seed: number) {
  let value = Math.imul(point + 1, 0x9e3779b1) ^ seed;
  value = Math.imul(value ^ (value >>> 16), 0x21f0aaad);
  value = Math.imul(value ^ (value >>> 15), 0x735a2d97);
  return ((value ^ (value >>> 15)) >>> 0) / 4294967296;
}

function HouseholdDots({ frame, theme, groups }: { frame: YearFrame; theme: Theme; groups: number[] }) {
  const canvas = useCanvas((context, width, height) => {
    const column = width / groups.length;
    for (const [place, index] of groups.entries()) {
      context.fillStyle = groupColor(index, theme);
      const count = frame.groups[index].households;
      for (let point = 0; point < count; point++) {
        const x = scatteredPosition(point, 911 + index * 773);
        const y = scatteredPosition(point, 4301 + index * 1537);
        context.globalAlpha = .27 + (point % 5) * .12;
        context.fillRect(place * column + 3 + x * (column - 6), 2 + y * (height - 4), 1.6, 1.6);
      }
    }
    context.globalAlpha = 1;
  });
  return <canvas className="flow-households" ref={canvas} aria-hidden="true" />;
}

export function Mechanism({ frame, classroom, stage, theme, reducedMotion, onStage }: Props) {
  const reformActive = classroom.scenario !== "baseline" && frame.year >= classroom.intervention;
  const donationActive = reformActive && classroom.scenario === "donation" && classroom.strength > 0 && classroom.amount > 0;
  const donationParticles = donationActive ? Math.max(2, Math.round(classroom.strength / 100 * 14)) : 0;

  return (
    <section id="mechanism" className="module mechanism" aria-labelledby="mechanism-title">
      <div className="panel-heading">
        <div><p className="module-label">POLICY FLOW</p><h2 id="mechanism-title">三次分配资金流</h2></div>
        <div className="segmented" role="group" aria-label="查看哪条分配路径">
          {STAGES.map((topic, index) => <button key={topic.code} type="button" data-flow-stage={index}
            aria-pressed={stage === index} onClick={() => onStage(index)}>{topic.title}</button>)}
        </div>
      </div>
      <div className="flow-routes">
        {(stage === 0 ? [0] : [1, 2]).map(index => {
          const topic = STAGES[index];
          const active = index === 0 || (index === 1 ? reformActive : donationActive);
          const particles = reducedMotion ? 0 : index === 2 ? donationParticles : active ? 5 : 0;
          return (
            <section className="flow-route" key={topic.code} data-focused={stage === index} aria-label={topic.title}>
              <header><strong>{topic.title}</strong><span>{index === 0 ? "市场收入" : active ? "生效中" : "当前情景未生效"}</span></header>
              <div className="flow-path" role="group" aria-label={topic.path.join(" → ")}>
                {topic.path.map((label, node) => {
                  const groups = index === 2 && node === 0 ? [4] : index === 1 && node === 2 ? [0] : index === 0 && node === 1 ? [0, 1, 2, 3, 4] : [];
                  const link = topic.links[node];
                  return <div className="flow-stop" key={label}>
                    <div className="flow-node">
                      <strong>{label}</strong>
                      {groups.length > 0 && <HouseholdDots frame={frame} theme={theme} groups={groups} />}
                    </div>
                    {link && <div className="flow-link" data-kind={link.kind}>
                      <span>{link.label}</span>
                      <i aria-hidden="true">{Array.from({ length: particles }, (_, particle) =>
                        <b key={particle} style={{ "--travel-offset": (-particle / particles * 2.6) + "s" } as CSSProperties} />)}</i>
                    </div>}
                  </div>;
                })}
              </div>
            </section>
          );
        })}
      </div>
      <p className="flow-description"><strong>第 {frame.year} 年 · 流向示意</strong>　节点内点阵表示示例家庭分布。流动粒子的疏密随演示强度变化，不代表实际金额或参与户数。</p>
    </section>
  );
}
