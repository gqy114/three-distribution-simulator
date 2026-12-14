import { memo } from "react";
import { FlowDiagram } from "./FlowDiagram";
import type { ClassroomSettings, CompareView, Theme, WorldFrames } from "./data";
import type { GroupInteraction } from "./visuals";

interface Props {
  worlds: WorldFrames;
  year: number;
  layout: CompareView;
  classroom: ClassroomSettings;
  theme: Theme;
  reducedMotion: boolean;
  interaction: GroupInteraction;
  pulseKey: string | null;
}

export const Mechanism = memo(function Mechanism({ worlds, year, layout, classroom, theme, reducedMotion, interaction, pulseKey }: Props) {
  const frame = worlds.policy[year];
  const freeFrame = worlds.free[year];
  return (
    <section id="mechanism" className="module mechanism" aria-labelledby="mechanism-title" data-layout={layout}>
      <div className="panel-heading">
        <h2 id="mechanism-title">三次分配资金流</h2>
        <span className="year-chip" data-year>第 {frame.year} 年</span>
      </div>
      {layout === "side" ? (
        <div className="flow-pair">
          <section className="flow-world" data-world="policy" aria-label="干预世界的资金流">
            <h3 className="world-tag"><i aria-hidden="true" />干预</h3>
            <FlowDiagram frame={frame} classroom={classroom} theme={theme} reducedMotion={reducedMotion}
              interaction={interaction} pulseKey={pulseKey} />
          </section>
          <section className="flow-world" data-world="free" aria-label="未干预世界，无政策资金流">
            <h3 className="world-tag"><i aria-hidden="true" />未干预</h3>
            <FlowDiagram frame={freeFrame} classroom={classroom} theme={theme} reducedMotion={reducedMotion}
              interaction={interaction} free />
          </section>
        </div>
      ) : (
        <FlowDiagram frame={frame} classroom={classroom} theme={theme} reducedMotion={reducedMotion}
          interaction={interaction} pulseKey={pulseKey} />
      )}
    </section>
  );
});
