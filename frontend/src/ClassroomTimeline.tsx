import type { CSSProperties } from "react";
import { LAST_YEAR, policyTimingHint } from "./domain/timeline";

interface Props {
  position: number;
  intervention: number | null;
  speed: number;
  playing: boolean;
  setSpeed: (rate: number) => void;
  togglePlayback: () => void;
  selectYear: (year: number) => void;
}

export function ClassroomTimeline({position, intervention, speed, playing, setSpeed, togglePlayback, selectYear}: Props) {
  const year = Math.floor(position);
  return (
    <section className="timeline" aria-label="仿真时间轴">
      <div className="timeline-actions">
        <button id="play" className="play" type="button" onClick={togglePlayback} aria-keyshortcuts="Space"
          title="空格键播放、暂停或重播">{year === LAST_YEAR ? "↻ 重播" : playing ? "Ⅱ 暂停" : "▶ 播放"}</button>
        <div id="speed" className="segmented speed" role="group" aria-label="播放速度">
          {[1, 2, 4].map(rate => <button key={rate} type="button" data-speed={rate} aria-pressed={rate === speed} onClick={() => setSpeed(rate)}>{rate}×</button>)}
        </div>
      </div>
      <div className="time-slider">
        <div className="time-heading"><label htmlFor="year">仿真时间轴</label><span className="timeline-hint">← / → 单步</span><output id="year-value" htmlFor="year">第 {year} 年</output></div>
        <div className="time-track" data-policy={intervention !== null} style={{
          "--progress": position / LAST_YEAR * 100 + "%",
          "--policy-position": intervention === null ? undefined : intervention / LAST_YEAR * 100 + "%",
        } as CSSProperties}>
          <input className="instrument-slider" id="year" type="range" min="0" max={LAST_YEAR} step="0.001" value={position}
            aria-valuetext={"第 " + year + " 年"}
            aria-keyshortcuts="ArrowLeft ArrowRight" onChange={event => selectYear(event.target.valueAsNumber)} />
          {intervention !== null && <button type="button" className="policy-marker" title={policyTimingHint(intervention)}
            aria-label={"跳到政策调整时间 第 " + intervention + " 年。 " + policyTimingHint(intervention)} onClick={() => selectYear(intervention)}>
            <span>第 {intervention} 年末调整</span>
          </button>}
        </div>
        <div className="time-ticks" aria-hidden="true">{[0, 10, 20, 30, 40, LAST_YEAR].map(tick => <span key={tick}>{tick} 年</span>)}</div>
      </div>
    </section>
  );
}
