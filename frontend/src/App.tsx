import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { HouseholdChart, WealthChart } from "./DistributionCharts";
import { ExperimentObservation } from "./ExperimentObservation";
import { FlowDiagram } from "./FlowDiagram";
import { Mechanism } from "./Mechanism";
import { PolicyComparison } from "./PolicyComparison";
import { TrendChart } from "./TrendChart";
import { CLASSROOM_DEFAULTS, CLASS_QUESTIONS, LAST_YEAR, SCENARIOS, STAGES, demoTimeline, percent } from "./data";
import type { ChartMode, ClassroomSettings, Scenario, Theme, YearFrame } from "./data";
import { Settings } from "./Settings";
import { SettingNumber } from "./SettingNumber";
import { CLASSROOM_FIELDS, DEFAULT_RATES } from "./settingsData";
import { useReducedMotion } from "./visuals";

const POLICY_STEPS = [
  { id: "growth", label: "劳动与资产收益" },
  { id: "tax", label: "所得税" },
  { id: "social", label: "社保医保支持" },
  { id: "donation", label: "公益捐赠" },
];

function ClassroomControls({ settings, onChange, onReset, onProfessional, resetCount }: {
  settings: ClassroomSettings;
  onChange: (settings: ClassroomSettings) => void;
  onReset: () => void;
  onProfessional: (group: string) => void;
  resetCount: number;
}) {
  const current = SCENARIOS.find(scenario => scenario.id === settings.scenario)!;
  const { strength } = settings;
  const strengthLabel = strength <= 30 ? "低" : strength < 70 ? "中" : "高";
  const donating = settings.scenario === "donation";
  const activeSteps = settings.scenario === "baseline" ? 1 : donating ? 4 : 3;

  return (
    <aside className="module controls" aria-labelledby="controls-title">
      <div className="controls-body" tabIndex={0} aria-label="课堂参数">
        <h2 id="controls-title">普通设置</h2>
        <section className="classroom-field">
          <h3 id="scenario-title">政策情景</h3>
          <div className="scenario-buttons" role="group" aria-labelledby="scenario-title" aria-describedby="scenario-note">
            {SCENARIOS.map(scenario => (
              <button key={scenario.id} type="button" data-scenario={scenario.id} aria-pressed={scenario.id === settings.scenario}
                onClick={() => onChange({ ...settings, scenario: scenario.id })}>
                <strong>{scenario.code}</strong><span>{scenario.label}</span>
              </button>
            ))}
          </div>
          <p id="scenario-note" className="helper"><strong>本情景</strong> · {current.description}</p>
        </section>
        <section className="classroom-field">
          <div className="field-heading">
            <label htmlFor="strength">{CLASSROOM_FIELDS.strength.label}</label>
            <output id="strength-value" htmlFor="strength">{strengthLabel} · {strength}%</output>
          </div>
          <input id="strength" className="instrument-slider" type="range" disabled={!donating} value={strength}
            min={CLASSROOM_FIELDS.strength.min} max={CLASSROOM_FIELDS.strength.max} step={CLASSROOM_FIELDS.strength.step}
            aria-describedby="strength-help" aria-valuetext={strengthLabel + "，" + strength + "%"}
            style={{ "--progress": strength + "%" } as CSSProperties}
            onChange={event => onChange({ ...settings, strength: event.target.valueAsNumber })} />
          <div className="slider-endpoints" aria-hidden="true"><span>较低</span><span>较高</span></div>
          <p id="strength-help" className="helper">{donating ? CLASSROOM_FIELDS.strength.help : "切换到 C 情景后，可观察捐赠力度的影响。"}</p>
        </section>
        {(["amount", "intervention"] as const).map(key => {
          const field = CLASSROOM_FIELDS[key];
          return (
            <section className="classroom-field" key={key}>
              <label htmlFor={key}>{field.label}</label>
              <SettingNumber key={resetCount} id={key} value={settings[key]} {...field} description={key + "-help"}
                disabled={key === "amount" ? !donating : settings.scenario === "baseline"}
                onChange={value => onChange({ ...settings, [key]: value })} />
              <p id={key + "-help"} className="helper">{field.help}</p>
            </section>
          );
        })}
        <nav className="policy-path-summary" aria-label="政策路径">
          <strong>政策路径</strong>
          <div>
            {POLICY_STEPS.slice(0, activeSteps).map(({ id, label }, index) => (
              <span key={id}>{index > 0 && <span aria-hidden="true"> → </span>}
                <a href={"#settings-group-" + id} title={"查看" + label + "的专业设置"} onClick={event => {
                  event.preventDefault();
                  onProfessional(id);
                }}>{label}</a>
              </span>
            ))}
          </div>
        </nav>
      </div>
      <div className="controls-footer">
        <button id="reset-experiment" type="button" className="button" title="恢复上方四项课堂设置" onClick={onReset}>恢复默认设置</button>
      </div>
    </aside>
  );
}

export function App() {
  const [classroom, setClassroom] = useState(CLASSROOM_DEFAULTS);
  const [comparison, setComparison] = useState<Scenario | "">("baseline");
  const [view, setView] = useState<"trend" | "flow">("trend");
  const [animateTrendIntro, setAnimateTrendIntro] = useState(true);
  const [position, setPosition] = useState(20);
  const positionRef = useRef(20);
  const year = Math.floor(position);
  const [mode, setMode] = useState<ChartMode>("amount");
  const [speed, setSpeed] = useState(1);
  const [playing, setPlaying] = useState(false);
  const [settingsGroup, setSettingsGroup] = useState<string | null>(null);
  const settingsOpen = settingsGroup !== null;
  const [applied, setApplied] = useState(DEFAULT_RATES);
  const [resetCount, setResetCount] = useState(0);
  const [theme, setTheme] = useState<Theme>("console");
  const [presentation, setPresentation] = useState(false);
  const [motionOverride, setMotionOverride] = useState<boolean | null>(null);
  const systemReducedMotion = useReducedMotion();
  const reducedMotion = motionOverride ?? systemReducedMotion;
  const [viewportWidth, setViewportWidth] = useState(() => window.innerWidth);
  useEffect(() => {
    const updateWidth = () => setViewportWidth(window.innerWidth);
    window.addEventListener("resize", updateWidth);
    return () => window.removeEventListener("resize", updateWidth);
  }, []);
  const chartFontScale = (presentation ? 1.2 : 1) * Math.max(1, Math.min(1.25, viewportWidth / 1920));
  const [hovered, setHovered] = useState<number | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const [question, setQuestion] = useState(0);
  const [adjustment, setAdjustment] = useState<string | null>(null);
  const previousSettings = useRef(CLASSROOM_DEFAULTS);
  const passedPolicy = useRef(new Set<string>());
  const [pulse, setPulse] = useState<string | null>(null);
  const frames = useMemo(() => demoTimeline(classroom), [classroom]);
  const comparative = useMemo(() => {
    const selection = SCENARIOS.find(item => item.id === comparison && item.id !== classroom.scenario);
    return selection ? { label: selection.code + " " + selection.label, frames: demoTimeline({ ...classroom, scenario: selection.id }) } : null;
  }, [classroom, comparison]);
  const frame = frames[year];
  const intervention = classroom.scenario === "baseline" ? null : classroom.intervention;
  const before = intervention !== null && intervention > 0 ? frames[intervention - 1] : null;
  const current = SCENARIOS.find(item => item.id === classroom.scenario)!;
  const policyStage = classroom.scenario === "donation" && classroom.strength > 0 && classroom.amount > 0 ? STAGES[2] : STAGES[1];
  const pulseKey = classroom.scenario + "/" + intervention;
  const modified = (Object.keys(CLASSROOM_DEFAULTS) as (keyof ClassroomSettings)[]).filter(key => classroom[key] !== CLASSROOM_DEFAULTS[key]).length
    + Object.keys(DEFAULT_RATES).filter(key => applied[key] !== DEFAULT_RATES[key]).length;
  const interaction = {
    active: hovered ?? pinned, pinned,
    onHover: setHovered,
    onPin: (group: number) => setPinned(current => current === group ? null : group),
  };
  const showFlow = () => {
    setAnimateTrendIntro(false);
    setView("flow");
  };
  function updateClassroom(settings: ClassroomSettings) {
    if (settings.scenario !== classroom.scenario && settings.scenario === comparison) setComparison(classroom.scenario);
    const previous = previousSettings.current;
    const notes: string[] = [];
    if (settings.scenario !== previous.scenario) {
      const next = SCENARIOS.find(item => item.id === settings.scenario)!;
      notes.push("切换到 " + next.code + " " + next.label + " 情景");
    }
    if (settings.strength !== previous.strength) notes.push((settings.strength > previous.strength ? "提高了" : "降低了") + "高收入家庭的捐赠力度");
    if (settings.amount !== previous.amount) notes.push((settings.amount > previous.amount ? "提高了" : "降低了") + "基准捐赠金额");
    if (settings.intervention !== previous.intervention) notes.push("把政策实施年份改为第 " + settings.intervention + " 年");
    if (notes.length > 0) setAdjustment(notes.join("，"));
    previousSettings.current = settings;
    setClassroom(settings);
  }

  function restoreClassroom() {
    updateClassroom(CLASSROOM_DEFAULTS);
    setAdjustment("恢复了默认设置");
    setResetCount(count => count + 1);
  }

  function openSettings(group: string) {
    setPlaying(false);
    setSettingsGroup(group);
  }

  const selectYear = useCallback((next: number) => {
    setPlaying(false);
    const bounded = Math.max(0, Math.min(next, LAST_YEAR));
    const previous = positionRef.current;
    positionRef.current = bounded;
    setPosition(bounded);
    if (intervention !== null && previous < intervention && bounded >= intervention && !passedPolicy.current.has(pulseKey)) {
      passedPolicy.current.add(pulseKey);
      setPulse(pulseKey);
    }
  }, [intervention, pulseKey]);

  const togglePlayback = useCallback(() => {
    if (positionRef.current === LAST_YEAR) {
      positionRef.current = 0;
      setPosition(0);
      setPlaying(true);
      return;
    }
    setPlaying(current => !current);
  }, []);

  useEffect(() => {
    if (!playing) return;
    let previous = performance.now();
    let animation: number;
    const advance = (now: number) => {
      const current = positionRef.current;
      // Resume from this point after a background tab or a long rendering pause.
      const elapsed = Math.max(0, Math.min(now - previous, 80));
      previous = now;
      const next = Math.min(current + elapsed * speed / 680, LAST_YEAR);
      positionRef.current = next;
      setPosition(next);
      if (intervention !== null && current < intervention && next >= intervention && !passedPolicy.current.has(pulseKey)) {
        passedPolicy.current.add(pulseKey);
        setPulse(pulseKey);
      }
      if (next < LAST_YEAR) animation = requestAnimationFrame(advance);
      else setPlaying(false);
    };
    animation = requestAnimationFrame(advance);
    return () => cancelAnimationFrame(animation);
  }, [intervention, playing, pulseKey, speed]);

  useEffect(() => {
    function handleKey(event: KeyboardEvent) {
      if (settingsOpen || event.defaultPrevented || event.repeat || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const target = event.target instanceof Element ? event.target : null;
      if ((event.key === "f" || event.key === "F") && !target?.closest("input, select, textarea, [contenteditable]")) {
        event.preventDefault();
        setPresentation(current => !current);
        return;
      }
      if (event.key === "Escape" && presentation && !document.fullscreenElement) setPresentation(false);
      if (target?.closest("input:not(#year), select, textarea, [contenteditable]")) return;
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        const current = positionRef.current;
        selectYear(event.key === "ArrowLeft" ? Math.ceil(current) - 1 : Math.floor(current) + 1);
      } else if (event.code === "Space" && !target?.closest("button, a")) {
        event.preventDefault();
        togglePlayback();
      }
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [presentation, selectYear, settingsOpen, togglePlayback]);

  useEffect(() => {
    const exitFullScreen = () => { if (!document.fullscreenElement) setPresentation(false); };
    document.addEventListener("fullscreenchange", exitFullScreen);
    return () => document.removeEventListener("fullscreenchange", exitFullScreen);
  }, []);

  return (
    <div className="instrument" data-theme={theme} data-presentation={presentation || undefined}>
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span><span>三次分配实验台</span>
          <span className="demo-badge">教学模拟数据</span>
        </div>
        <div className="top-actions">
          <span className="console-status" data-playing={playing} title="显示仿真当前是否正在播放"><i aria-hidden="true" />{playing ? "播放中" : "已暂停"}</span>
          <button id="theme" className="button" type="button" aria-pressed={theme === "projection"} title="切换适合投影的浅色主题"
            onClick={() => setTheme(current => current === "console" ? "projection" : "console")}><span aria-hidden="true">☼</span> 浅色投影</button>
          <button id="motion" className="button" type="button" aria-pressed={reducedMotion} title="关闭粒子拖尾与闪烁，只保留静态箭头"
            onClick={() => setMotionOverride(current => !(current ?? systemReducedMotion))}><span aria-hidden="true">◐</span> 减少动画</button>
          <button id="presentation" className="button" type="button" aria-pressed={presentation} title="切换专注图表的课堂展示布局" onClick={() => {
            if (presentation) {
              setPresentation(false);
              if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
            } else {
              setPresentation(true);
              if (document.fullscreenEnabled) void document.documentElement.requestFullscreen().catch(() => undefined);
            }
          }}><span aria-hidden="true">⛶</span> {presentation ? "退出展示" : "展示模式"}</button>
          <button id="open-settings" className="button" type="button" aria-haspopup="dialog" title="查看模型参数和口径说明" onClick={() => openSettings("")}><span aria-hidden="true">⋯</span> 专业设置</button>
        </div>
      </header>
      <main className="workspace">
        <section className="classroom-context" aria-label="当前课堂情景">
          <div className="scenario-strip">
            <strong className="current-scenario">当前：{current.code} {current.label}</strong>
            <label className="reference-scenario">对照
              <select id="comparison" value={comparison} onChange={event => {
                const scenario = event.target.value as Scenario | "";
                setComparison(scenario);
                if (scenario) { setMode("low"); setView("trend"); }
                else if (mode === "low") setMode("amount");
              }}>
                <option value="">未开启</option>
                {SCENARIOS.map(scenario => <option key={scenario.id} value={scenario.id} disabled={scenario.id === classroom.scenario}>{scenario.code} {scenario.label}</option>)}
              </select>
            </label>
            <strong className="context-year">第 {year} 年</strong>
            {modified > 0 && <span className="custom-badge">含自定义参数</span>}
            <div className="segmented view-switch" role="group" aria-label="主图视图">
              <button type="button" data-view="trend" aria-pressed={view === "trend"} onClick={() => setView("trend")}>财富趋势</button>
              <button type="button" data-view="flow" aria-pressed={view === "flow"} onClick={showFlow}>资金流</button>
            </div>
          </div>
          <div className="classroom-question">
            <p><span>课堂问题</span> {question === 0 && intervention === null
              ? "从第 0 年到当前年份，低收入组的财富占比怎样变了？"
              : CLASS_QUESTIONS[question].text}</p>
            <select aria-label="切换课堂问题" value={question} onChange={event => setQuestion(Number(event.target.value))}>
              {CLASS_QUESTIONS.map((item, index) => <option key={item.label} value={index}>{item.label}</option>)}
            </select>
          </div>
        </section>
        <div className="dashboard">
          {!presentation &&
            <ClassroomControls settings={classroom} resetCount={resetCount} onChange={updateClassroom}
              onReset={restoreClassroom} onProfessional={openSettings} />}
          <section className="charts" aria-label="联动图表">
            {view === "trend" ? <TrendChart frames={frames} comparison={comparative} year={year} position={position} mode={mode} theme={theme}
              animateIntro={animateTrendIntro}
              intervention={intervention} policyPath={intervention === null ? null : policyStage.path.join(" → ")}
              pulse={pulse === pulseKey} reducedMotion={reducedMotion} fontScale={chartFontScale} interaction={interaction} onYear={selectYear} onMode={setMode} />
              : <Mechanism frame={frame} classroom={classroom} theme={theme}
                reducedMotion={reducedMotion} interaction={interaction} pulseKey={pulse === pulseKey ? pulseKey : null} />}
            <div className="detail-grid">
              <WealthChart frame={frame} next={frames[Math.min(year + 1, LAST_YEAR)]} progress={reducedMotion ? 0 : position - year}
                initial={frames[0]} peak={Math.max(...frames.map(entry => entry.totalAssets))} theme={theme} interaction={interaction} />
              <HouseholdChart frame={frame} next={frames[Math.min(year + 1, LAST_YEAR)]} progress={reducedMotion ? 0 : position - year}
                initial={frames[0]} theme={theme} interaction={interaction} />
            </div>
            {!presentation &&
              <div className="result-row">
                <PolicyComparison frame={frame} before={before} intervention={intervention}
                  comparison={comparative ? { label: comparative.label, frame: comparative.frames[year] } : null}
                  reducedMotion={reducedMotion} />
                <ExperimentObservation frame={frame} initial={frames[0]} before={before} intervention={intervention}
                  comparison={comparative ? { label: comparative.label, frame: comparative.frames[year] } : null}
                  adjustment={adjustment} />
              </div>}
            {presentation && view === "trend" &&
              <div className="presentation-band">
                <section className="module flow-strip" aria-label="精简资金流">
                  <FlowDiagram frame={frame} classroom={classroom} theme={theme} reducedMotion={reducedMotion}
                    interaction={interaction} compact pulseKey={pulse === pulseKey ? pulseKey : null} />
                </section>
                <PolicyComparison frame={frame} before={before} intervention={intervention}
                  comparison={comparative ? { label: comparative.label, frame: comparative.frames[year] } : null}
                  reducedMotion={reducedMotion} />
              </div>}
          </section>
        </div>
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
              {intervention !== null && <button type="button" className="policy-marker" title={"跳到干预年份 " + intervention}
                aria-label={"跳到干预年份 " + intervention} onClick={() => selectYear(intervention)}>
                <span>政策 · 第 {intervention} 年</span>
              </button>}
            </div>
            <div className="time-ticks" aria-hidden="true">{[0, 10, 20, 30, 40, LAST_YEAR].map(tick => <span key={tick}>{tick} 年</span>)}</div>
          </div>
        </section>
      </main>
      {settingsGroup !== null && <Settings initialGroup={settingsGroup} classroom={classroom} rates={applied}
        modified={modified} resetCount={resetCount} onClassroom={updateClassroom}
        preview={"第 " + year + " 年 · 低收入组资产占比 " + percent.format(frame.groups[0].wealthShare)}
        onRate={(key, value) => setApplied(current => ({ ...current, [key]: value }))}
        onRestore={() => { restoreClassroom(); setApplied(DEFAULT_RATES); }}
        onClose={() => setSettingsGroup(null)} />}
    </div>
  );
}
