import { memo } from "react";
import { FlowDiagram } from "./FlowDiagram";
import { FundingSummary } from "./FundingSummary";
import type { ClassroomSettings, CompareView, FundingSeries, Theme, WorldFrames } from "./data";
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
  funding?: FundingSeries;
}

export const Mechanism = memo(function Mechanism({ worlds, year, layout, classroom, theme, reducedMotion, interaction, pulseKey, funding }: Props) {
  const frame = worlds.intervention[year];
  const baselineFrame = worlds.baseline[year];
  return (
    <section id="mechanism" className="module mechanism" aria-labelledby="mechanism-title">
      <div className="panel-heading">
        <div>
          <h2 id="mechanism-title">三次分配资金流</h2>
          <p className="policy-path"><b>政策干预情景</b> · 基准情景维持干预前规则，不随课堂参数改变</p>
        </div>
        <span className="year-chip" data-year>第 {frame.year} 年</span>
      </div>
      {layout === "side" ? (
        <div className="flow-pair">
          <section className="flow-world" data-world="intervention" aria-label="政策干预情景的资金流">
            <h3 className="world-tag"><i aria-hidden="true" />政策干预情景</h3>
            <FlowDiagram frame={frame} classroom={classroom} theme={theme} reducedMotion={reducedMotion}
              interaction={interaction} pulseKey={pulseKey} />
          </section>
          <section className="flow-world" data-world="baseline" aria-label="基准情景资金流">
            <h3 className="world-tag"><i aria-hidden="true" />基准情景</h3>
            <FlowDiagram frame={baselineFrame} classroom={classroom} theme={theme} reducedMotion={reducedMotion}
              interaction={interaction} baseline />
          </section>
        </div>
      ) : (
        <FlowDiagram frame={frame} classroom={classroom} theme={theme} reducedMotion={reducedMotion}
          interaction={interaction} pulseKey={pulseKey} />
      )}
      <FundingSummary funding={funding} year={year} />
    </section>
  );
});
