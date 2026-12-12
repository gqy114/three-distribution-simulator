import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import { HouseholdChart, WealthChart } from "./DistributionCharts";
import { ExperimentObservation } from "./ExperimentObservation";
import { Mechanism } from "./Mechanism";
import { TrendChart } from "./TrendChart";
import { CLASSROOM_DEFAULTS, CLASS_QUESTIONS, LAST_YEAR, SCENARIOS, STAGES, demoTimeline } from "./data";
import type { ChartMode, ClassroomSettings, Scenario, Theme, YearFrame } from "./data";
import { RECOMMENDED_SETTINGS, Settings } from "./Settings";
import { useReducedMotion } from "./visuals";

interface NumberFieldProps {
  id: string;
  label: string;
  unit: string;
  min: number;
  max: number;
  step: number;
  value: number;
  onChange: (value: number) => void;
}

function NumberField({ id, label, unit, min, max, step, value, onChange }: NumberFieldProps) {
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState(false);
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="number-field">
        <input id={id} type="number" min={min} max={max} step={step} required value={draft ?? value}
          aria-invalid={error} aria-describedby={error ? id + "-error" : undefined}
          onChange={event => {
            setDraft(event.target.value);
            setError(false);
          }}
          onBlur={event => {
            if (event.target.validity.valid) {
              onChange(event.target.valueAsNumber);
              setDraft(null);
            } else {
              setError(true);
            }
          }}
          onKeyDown={event => { if (event.key === "Enter") event.currentTarget.blur(); }}
        />
        <span>{unit}</span>
      </div>
      {error && <p id={id + "-error"} className="field-error" role="status">请输入 {min}～{max} 之间的数值，步长为 {step}。</p>}
    </div>
  );
}

function ClassroomControls({ settings, comparison, rates, onChange, onComparison, onStage, onReset, onProfessional }: {
  settings: ClassroomSettings;
  comparison: Scenario | "";
  rates: Record<string, number>;
  onChange: (settings: ClassroomSettings) => void;
  onComparison: (scenario: Scenario | "") => void;
  onStage: (stage: number) => void;
  onReset: () => void;
  onProfessional: () => void;
}) {
  const current = SCENARIOS.find(scenario => scenario.id === settings.scenario)!;
  return (
    <aside className="module controls" aria-labelledby="controls-title">
      <div className="panel-heading"><div><p className="module-label">EXPERIMENT</p><h2 id="controls-title">情景控制</h2></div></div>
      <div className="scenario-buttons" role="group" aria-label="实验情景">
        {SCENARIOS.map(scenario => (
          <button key={scenario.id} type="button" data-scenario={scenario.id} aria-pressed={scenario.id === settings.scenario}
            onClick={() => onChange({ ...settings, scenario: scenario.id })}>
            <strong>{scenario.code}</strong><span>{scenario.label}</span>
          </button>
        ))}
      </div>
      <p id="scenario-note" className="helper"><strong>本情景</strong> · {current.description}</p>
      <div className="comparison-field">
        <label htmlFor="comparison">选择对照情景</label>
        <select id="comparison" value={comparison} onChange={event => onComparison(event.target.value as Scenario | "")}>
          <option value="">关闭对比</option>
          {SCENARIOS.map(scenario => <option key={scenario.id} value={scenario.id} disabled={scenario.id === settings.scenario}>{scenario.code} · {scenario.label}</option>)}
        </select>
      </div>
      {settings.scenario !== "baseline" && (
        <div className="control-fields" id="donation-fields">
          <NumberField id="intervention" label="干预年份" unit="年" min={1} max={LAST_YEAR} step={1} value={settings.intervention}
            onChange={intervention => onChange({ ...settings, intervention })} />
          {settings.scenario === "donation" && <>
            <div className="field">
              <div className="field-heading"><label htmlFor="strength">演示捐赠强度</label><output id="strength-value" htmlFor="strength">{settings.strength}%</output></div>
              <input id="strength" className="instrument-slider" type="range" min="0" max="100" step="5" value={settings.strength}
                style={{ "--progress": settings.strength + "%" } as CSSProperties}
                onChange={event => onChange({ ...settings, strength: event.target.valueAsNumber })} />
            </div>
            <NumberField id="amount" label="基准捐赠金额" unit="元" min={0} max={100000} step={100} value={settings.amount}
              onChange={amount => onChange({ ...settings, amount })} />
            <p className="helper">用于调节高收入家庭捐赠情景的教学演示参数。</p>
          </>}
        </div>
      )}
      <div className="mechanism-controls">
        <h3>在资金流图中查看</h3>
        {STAGES.map((topic, index) => (
          <button key={topic.code} type="button" data-stage={index} onClick={() => onStage(index)}>
            <span>{topic.code}</span>{topic.title}<i>查看路径 →</i>
          </button>
        ))}
      </div>
      <section className="classroom-parameter-card" aria-labelledby="redistribution-settings">
        <h3 id="redistribution-settings">再分配 · 模型参数</h3>
        <dl>
          <div><dt>五级边际所得税率</dt><dd>{Object.values(rates).map(value => value + "%").join(" / ")}</dd></div>
          <div><dt>低收入家庭社保医保专项比例</dt><dd>所得税收入的 10%</dd></div>
        </dl>
        <p className="helper">模型口径供课堂讲解，演示曲线使用示例数据。</p>
        <button type="button" className="button" onClick={onProfessional}>查看和调整专业参数</button>
      </section>
      <button id="reset-experiment" type="button" className="button reset-experiment" onClick={onReset}>↺　重置课堂设置</button>
    </aside>
  );
}

function ClassroomDrawer({ title, id, onClose, children }: { title: string; id: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (!ref.current?.open) ref.current?.showModal(); }, []);
  return (
    <dialog id={id} ref={ref} className="classroom-drawer" aria-labelledby={id + "-title"} onClose={onClose}>
      <header className="drawer-header"><h2 id={id + "-title"}>{title}</h2><button type="button" className="button close" onClick={() => ref.current?.close()}>关闭</button></header>
      <div className="drawer-body">{children}</div>
    </dialog>
  );
}

export function App() {
  const [classroom, setClassroom] = useState(CLASSROOM_DEFAULTS);
  const [comparison, setComparison] = useState<Scenario | "">("baseline");
  const [stage, setStage] = useState(2);
  const [view, setView] = useState<"trend" | "flow">("trend");
  const [year, setYear] = useState(20);
  const [mode, setMode] = useState<ChartMode>("amount");
  const [speed, setSpeed] = useState(1);
  const [playing, setPlaying] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [drawer, setDrawer] = useState<"controls" | "observation" | null>(null);
  const [applied, setApplied] = useState(RECOMMENDED_SETTINGS);
  const [resetCount, setResetCount] = useState(0);
  const [theme, setTheme] = useState<Theme>("console");
  const [presentation, setPresentation] = useState(false);
  const [hovered, setHovered] = useState<number | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const [question, setQuestion] = useState(0);
  const passedPolicy = useRef(new Set<string>());
  const [pulse, setPulse] = useState<string | null>(null);
  const reducedMotion = useReducedMotion();
  const frames = useMemo(() => demoTimeline(classroom), [classroom]);
  const comparative = useMemo(() => {
    const selection = SCENARIOS.find(item => item.id === comparison && item.id !== classroom.scenario);
    return selection ? { label: selection.code + " " + selection.label, frames: demoTimeline({ ...classroom, scenario: selection.id }) } : null;
  }, [classroom, comparison]);
  const frame = frames[year];
  const intervention = classroom.scenario === "baseline" ? null : classroom.intervention;
  const current = SCENARIOS.find(item => item.id === classroom.scenario)!;
  const policyStage = classroom.scenario === "donation" && classroom.strength > 0 && classroom.amount > 0 ? STAGES[2] : STAGES[1];
  const pulseKey = classroom.scenario + "/" + intervention;
  const custom = Object.keys(RECOMMENDED_SETTINGS).some(key => applied[key] !== RECOMMENDED_SETTINGS[key]);
  const interaction = {
    active: hovered ?? pinned, pinned,
    onHover: setHovered,
    onPin: (group: number) => setPinned(current => current === group ? null : group),
  };
  const selectYear = useCallback((next: number) => {
    setPlaying(false);
    setYear(Math.max(0, Math.min(next, LAST_YEAR)));
  }, []);

  const togglePlayback = useCallback(() => {
    if (year === LAST_YEAR) {
      setYear(0);
      setPlaying(true);
      return;
    }
    setPlaying(current => !current);
  }, [year]);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => setYear(current => Math.min(current + 1, LAST_YEAR)), 680 / speed);
    return () => window.clearInterval(timer);
  }, [playing, speed]);

  useEffect(() => {
    if (year === LAST_YEAR) setPlaying(false);
  }, [year]);

  useEffect(() => {
    if (playing && year === intervention && !passedPolicy.current.has(pulseKey)) {
      passedPolicy.current.add(pulseKey);
      setPulse(pulseKey);
    }
  }, [intervention, playing, pulseKey, year]);

  useEffect(() => {
    function handleKey(event: KeyboardEvent) {
      if (settingsOpen || drawer || event.defaultPrevented || event.repeat || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const target = event.target instanceof Element ? event.target : null;
      if (event.key === "Escape" && presentation && !document.fullscreenElement) setPresentation(false);
      if (target?.closest("input, select, textarea, [contenteditable]")) return;
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        selectYear(year + (event.key === "ArrowLeft" ? -1 : 1));
      } else if (event.code === "Space" && !target?.closest("button, a")) {
        event.preventDefault();
        togglePlayback();
      }
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [drawer, presentation, selectYear, settingsOpen, togglePlayback, year]);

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
          <span className="console-status" data-playing={playing}><i />{playing ? "运行中" : "已暂停"}<span>YEAR {String(year).padStart(2, "0")}/{LAST_YEAR}</span></span>
          {!presentation && <button id="open-classroom" className="button" type="button" aria-haspopup="dialog" onClick={() => setDrawer("controls")}>情景参数</button>}
          {!presentation && <button id="open-observation" className="button" type="button" aria-haspopup="dialog" onClick={() => setDrawer("observation")}>实验观察</button>}
          <button id="theme" className="button" type="button" aria-pressed={theme === "projection"}
            onClick={() => setTheme(current => current === "console" ? "projection" : "console")}>浅色投影</button>
          <button id="presentation" className="button" type="button" aria-pressed={presentation} onClick={() => {
            if (presentation) {
              setPresentation(false);
              if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
            } else {
              setPresentation(true);
              if (document.fullscreenEnabled) void document.documentElement.requestFullscreen().catch(() => undefined);
            }
          }}>{presentation ? "退出展示" : "展示模式"}</button>
          <button id="open-settings" className="button" type="button" aria-haspopup="dialog" onClick={() => {
            setPlaying(false);
            setSettingsOpen(true);
          }}>⋯ <span>专业设置</span></button>
        </div>
      </header>
      <main className="workspace">
        <section className="classroom-context" aria-label="当前课堂情景">
          <div className="scenario-strip">
            <strong className="current-scenario">当前：{current.code} {current.label}</strong>
            <span className="reference-scenario">对照：{comparative?.label ?? "未开启"}</span>
            <strong className="context-year">第 {year} 年</strong>
            {custom && !presentation && <span className="custom-badge">自定义模型参数 · 教学演示数据</span>}
            <div className="segmented view-switch" role="group" aria-label="主图视图">
              <button type="button" data-view="trend" aria-pressed={view === "trend"} onClick={() => setView("trend")}>财富趋势</button>
              <button type="button" data-view="flow" aria-pressed={view === "flow"} onClick={() => setView("flow")}>资金流</button>
            </div>
          </div>
          <div className="classroom-question">
            <p><span>课堂问题 · 示例</span> {question === 0 && intervention === null
              ? "从第 0 年到当前年份，低收入组的财富占比怎样变了？"
              : CLASS_QUESTIONS[question].text}</p>
            <select aria-label="切换课堂问题" value={question} onChange={event => setQuestion(Number(event.target.value))}>
              {CLASS_QUESTIONS.map((item, index) => <option key={item.label} value={index}>{item.label}</option>)}
            </select>
          </div>
        </section>
        <div className="dashboard">
          <section className="charts" aria-label="联动图表">
            {view === "trend" ? <TrendChart frames={frames} comparison={comparative} year={year} mode={mode} theme={theme}
              intervention={intervention} policyPath={intervention === null ? null : policyStage.path.join(" → ")}
              pulse={pulse === pulseKey} reducedMotion={reducedMotion} interaction={interaction} onYear={selectYear} onMode={setMode} />
              : <Mechanism frame={frame} classroom={classroom} stage={stage} theme={theme}
                reducedMotion={reducedMotion} onStage={setStage} />}
            <div className="detail-grid">
              <WealthChart frame={frame} initial={frames[0]} peak={Math.max(...frames.map(entry => entry.totalAssets))} theme={theme} interaction={interaction} />
              <HouseholdChart frame={frame} initial={frames[0]} theme={theme} interaction={interaction} />
            </div>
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
              "--progress": year / LAST_YEAR * 100 + "%",
              "--policy-position": intervention === null ? undefined : intervention / LAST_YEAR * 100 + "%",
            } as CSSProperties}>
              <input className="instrument-slider" id="year" type="range" min="0" max={LAST_YEAR} step="1" value={year}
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
      {drawer === "controls" && <ClassroomDrawer title="情景参数" id="classroom-drawer" onClose={() => setDrawer(null)}>
        <ClassroomControls key={resetCount} settings={classroom} comparison={comparison} rates={applied} onComparison={scenario => {
          setComparison(scenario);
          if (scenario) { setMode("low"); setView("trend"); }
          else if (mode === "low") setMode("amount");
        }} onChange={settings => {
          if (settings.scenario !== classroom.scenario) {
            setStage(settings.scenario === "baseline" ? 0 : settings.scenario === "redistribution" ? 1 : 2);
            if (settings.scenario === comparison) setComparison(classroom.scenario);
          }
          setClassroom(settings);
        }} onStage={index => {
          setStage(index);
          setView("flow");
          setDrawer(null);
        }} onReset={() => {
          setPlaying(false);
          setClassroom(CLASSROOM_DEFAULTS);
          setComparison("baseline");
          setView("trend");
          setMode("amount");
          setStage(2);
          setYear(0);
          setHovered(null);
          setPinned(null);
          passedPolicy.current.clear();
          setPulse(null);
          setResetCount(count => count + 1);
        }} onProfessional={() => { setDrawer(null); setPlaying(false); setSettingsOpen(true); }} />
      </ClassroomDrawer>}
      {drawer === "observation" && <ClassroomDrawer title="实验观察" id="observation-drawer" onClose={() => setDrawer(null)}>
        <ExperimentObservation frame={frame} initial={frames[0]} comparison={comparative
          ? { label: comparative.label, frame: comparative.frames[year] }
          : null} />
      </ClassroomDrawer>}
      {settingsOpen && <Settings applied={applied} onApply={setApplied} onClose={() => setSettingsOpen(false)} />}
    </div>
  );
}
