import { memo } from "react";
import { FlowDiagram } from "./FlowDiagram";
import type { ClassroomSettings, Theme, YearFrame } from "./data";
import type { GroupInteraction } from "./visuals";

interface Props {
  frame: YearFrame;
  classroom: ClassroomSettings;
  theme: Theme;
  reducedMotion: boolean;
  interaction: GroupInteraction;
  pulseKey: string | null;
}

export const Mechanism = memo(function Mechanism({ frame, classroom, theme, reducedMotion, interaction, pulseKey }: Props) {
  return (
    <section id="mechanism" className="module mechanism" aria-labelledby="mechanism-title">
      <div className="panel-heading">
        <h2 id="mechanism-title">三次分配资金流</h2>
        <span className="year-chip" data-year>第 {frame.year} 年</span>
      </div>
      <FlowDiagram frame={frame} classroom={classroom} theme={theme} reducedMotion={reducedMotion}
        interaction={interaction} pulseKey={pulseKey} />
    </section>
  );
});
