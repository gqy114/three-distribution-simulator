import { memo } from "react";
import { FlowDiagram } from "./FlowDiagram";
import type { ClassroomSettings, Theme, WorldFrames } from "./data";
import type { GroupInteraction } from "./visuals";

interface Props {
  worlds: WorldFrames;
  year: number;
  classroom: ClassroomSettings;
  theme: Theme;
  reducedMotion: boolean;
  interaction: GroupInteraction;
  pulseKey: string | null;
}

export const Mechanism = memo(function Mechanism({ worlds, year, classroom, theme, reducedMotion, interaction, pulseKey }: Props) {
  const frame = worlds.intervention[year];
  return (
    <section id="mechanism" className="module mechanism" aria-labelledby="mechanism-title">
      <div className="panel-heading">
        <div>
          <h2 id="mechanism-title">三次分配资金流</h2>
          <p className="policy-path"><b>政策干预情景</b> · 基准情景维持干预前规则，不随课堂参数改变</p>
        </div>
        <span className="year-chip" data-year>第 {frame.year} 年</span>
      </div>
      <FlowDiagram frame={frame} classroom={classroom} theme={theme} reducedMotion={reducedMotion}
        interaction={interaction} pulseKey={pulseKey} />
    </section>
  );
});
