import { clampTimelinePosition, crossesPolicyBoundary, policyTimingHint, snapshotProgress } from "./domain/timeline";
import { DATA_CAPABILITY_CONFIG, detectWorldCapabilities, quantizeDifference } from "./domain/dataCapabilities";
import type { SimulationDataset } from "./domain/dataCapabilities";
import { detectChangedConductionNodes } from "./domain/conduction";
import type { ConductionNodeId } from "./domain/conduction";
import { FRONTEND_FALLBACK_PARAMETER_CAPABILITIES, isParameterWired } from "./domain/parameterCapabilities";
import { countModifiedParameters } from "./domain/parameterModification";
import type {
  MedicalStandardModification,
  ModificationBaseline,
} from "./domain/parameterModification";
import {
  B2PresetError,
  buildPresetComparisonRequest,
  createB2Draft,
  readB2Preset,
} from "./domain/b2Preset";
import type { B2Draft, B2Preset } from "./domain/b2Preset";
import type { PresetCatalogLoader } from "./domain/comparisonApi";
import {
  cloneTaxBrackets,
  createSimulationInput,
  DEFAULT_TAX_BRACKETS,
  taxLimitCapabilityKey,
  taxRateCapabilityKey,
} from "./domain/taxBrackets";
import type { SimulationInput, TaxBracket } from "./domain/taxBrackets";
import { useBackendSimulation } from "./domain/useBackendSimulation";
import type {
  BackendSimulationLoader,
  SimulationLoader,
} from "./domain/useBackendSimulation";
import type { SimulationMode, SimulationRun } from "./domain/simulationRun";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { CustomParameterBadge } from "./CustomParameterBadge";
import { HouseholdChart, WealthChart } from "./DistributionCharts";
import { ExperimentObservation } from "./ExperimentObservation";
import { totalWan, wealthLabel } from "./domain/wealth";
import { localPolicyChanges } from "./domain/comparisonRequest";
import type { PresetPolicyOverrides } from "./domain/b2Preset";
import { differenceText } from "./domain/differenceDisplay";
import { Mechanism } from "./Mechanism";
import { PolicyComparison } from "./PolicyComparison";
import { TrendChart } from "./TrendChart";
import { CLASSROOM_DEFAULTS, CLASS_QUESTIONS, LAST_YEAR, SCENARIOS, STAGES, availableClassQuestions, demoWorldFrames, formatShare } from "./data";
import type { ChartMode, ClassroomSettings, CompareView, Theme, WorldFrames } from "./data";
import { DataSourceBadge } from "./DataSourceBadge";
import { DataModeSelector } from "./DataModeSelector";
import type { PresetCatalogViewState } from "./DataModeSelector";
import { Settings } from "./Settings";
import { SettingNumber } from "./SettingNumber";
import { CLASSROOM_FIELDS } from "./settingsData";
import { useReducedMotion } from "./visuals";
import "./effects.css";

const POLICY_STEPS = [
  { id: "growth", label: "劳动与资产收益" },
  { id: "tax", label: "所得税" },
  { id: "social", label: "社保医保支持" },
  { id: "donation", label: "公益捐赠" },
];

export type { BackendSimulationLoader, SimulationLoader } from "./domain/useBackendSimulation";

interface AppProps {
  /** 可注入的后端传输层。返回值必须先经未知数据校验，再由适配器转换成页面数据。 */
  loadSimulation?: SimulationLoader | BackendSimulationLoader;
  loadPresetCatalog?: PresetCatalogLoader;
}

function ClassroomControls({ settings, dataMode, baselineStrength, onChange, onReset, onProfessional, resetCount }: {
  settings: ClassroomSettings;
  dataMode: SimulationMode;
  baselineStrength: number;
  onChange: (settings: ClassroomSettings) => void;
  onReset: () => void;
  onProfessional: (group: string) => void;
  resetCount: number;
}) {
  const current = SCENARIOS.find(scenario => scenario.id === settings.scenario)!;
  const { strength } = settings;
  const strengthLabel = strength <= 0.5 ? "低" : strength < 1.5 ? "中" : "高";
  const donating = settings.scenario === "donation";
  const activeSteps = settings.scenario === "baseline" ? 1 : donating ? 4 : 3;
  const b2Mode = dataMode === "b2_preset";

  return (
    <aside className="module controls" aria-labelledby="controls-title">
      <div className="controls-body" tabIndex={0} aria-label="课堂参数">
        <h2 id="controls-title">普通设置</h2>
        <p className="controls-scope">参数只改变政策干预情景，基准情景始终维持干预前规则。</p>
        <section className="classroom-field">
          <h3 id="scenario-title">干预政策</h3>
          <div className="scenario-buttons" role="group" aria-labelledby="scenario-title" aria-describedby="scenario-note">
            {SCENARIOS.map(scenario => (
              <button key={scenario.id} type="button" data-scenario={scenario.id} aria-pressed={scenario.id === settings.scenario}
                onClick={() => onChange({ ...settings, scenario: scenario.id })}>
                <strong>{scenario.code}</strong><span>{scenario.label}</span>
              </button>
            ))}
          </div>
          <p id="scenario-note" className="helper"><strong>本政策</strong> · {current.description}</p>
        </section>
        <section className="classroom-field">
          <div className="field-heading">
            <label htmlFor="strength">{CLASSROOM_FIELDS.strength.label}</label>
            <output id="strength-value" htmlFor="strength">{strengthLabel} · {strength.toFixed(1)}×</output>
          </div>
          <input id="strength" className="instrument-slider" type="range" disabled={!donating} value={strength}
            min={CLASSROOM_FIELDS.strength.min} max={CLASSROOM_FIELDS.strength.max} step={CLASSROOM_FIELDS.strength.step}
            aria-describedby="strength-help" aria-valuetext={strengthLabel + "，" + strength.toFixed(1) + " 倍"}
            style={{ "--progress": Math.min(100, Math.max(0, strength / 2 * 100)) + "%" } as CSSProperties}
            onChange={event => onChange({ ...settings, strength: event.target.valueAsNumber })} />
          <div className="slider-endpoints" aria-hidden="true"><span>关闭 0×</span><span>基准 1×</span><span>增强 2×</span></div>
          <p id="strength-help" className="helper">{donating
            ? CLASSROOM_FIELDS.strength.help + (b2Mode ? " 当前方案基准为 " + baselineStrength + " 倍。" : "")
            : "切换到 C 情景后，可观察捐赠力度的影响。"}</p>
        </section>
        {(b2Mode ? (["intervention"] as const) : (["amount", "intervention"] as const)).map(key => {
          const field = CLASSROOM_FIELDS[key];
          return (
            <section className="classroom-field" key={key}>
              <label htmlFor={key}>{field.label}</label>
              <SettingNumber key={resetCount} id={key} value={settings[key]} {...field} description={key + "-help"}
                disabled={key === "amount" ? !donating : settings.scenario === "baseline"}
                onChange={value => onChange({ ...settings, [key]: value })} />
              <p id={key + "-help"} className="helper">{key === "intervention" ? settings.scenario === "baseline" ? "基准情景不调整，选择 B 或 C 后设置。" : settings.intervention === LAST_YEAR ? "仿真期内不生效" : "第 " + settings.intervention + " 年末调整，第 " + (settings.intervention + 1) + " 年生效" : field.help}</p>
            </section>
          );
        })}
        {b2Mode && settings.scenario !== "baseline" && <div className="quick-settings">
          <button className="button" type="button" onClick={() => onProfessional("tax")}>调整所得税</button>
          <button className="button" type="button" onClick={() => onProfessional("medical")}>调整医保</button>
        </div>}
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
        <button id="reset-experiment" type="button" className="button"
          title={b2Mode ? "恢复 课堂试用方案的基准设置" : "恢复当前样本的基准参数"} onClick={onReset}>
          {b2Mode ? "恢复基准" : "恢复默认设置"}
        </button>
      </div>
    </aside>
  );
}

export function App({ loadSimulation, loadPresetCatalog }: AppProps = {}) {
  const [localClassroom, setLocalClassroom] = useState<ClassroomSettings>(() => ({ ...CLASSROOM_DEFAULTS }));
  const [localTaxBrackets, setLocalTaxBrackets] = useState<TaxBracket[]>(() => cloneTaxBrackets(DEFAULT_TAX_BRACKETS));
  const [dataMode, setDataMode] = useState<SimulationMode>("local_full");
  const [b2Draft, setB2Draft] = useState<B2Draft | null>(null);
  const [catalog, setCatalog] = useState<PresetCatalogViewState>({
    status: "idle",
    preset: null,
    metadata: null,
    error: null,
  });
  const catalogAbort = useRef<AbortController | null>(null);
  const catalogSequence = useRef(0);
  useEffect(() => () => {
    catalogSequence.current += 1;
    catalogAbort.current?.abort();
  }, []);
  const b2Active = dataMode === "b2_preset" && b2Draft !== null;
  const classroom = b2Active && b2Draft ? b2Draft.classroom : localClassroom;
  const taxBrackets = b2Active && b2Draft ? b2Draft.taxBrackets : localTaxBrackets;
  const medicalStandard = b2Active && b2Draft ? b2Draft.medicalStandard : undefined;
  const b2Baseline = useMemo(
    () => b2Draft ? createB2Draft(b2Draft.preset) : null,
    [b2Draft?.preset],
  );
  const simulationInput = useMemo(
    () => createSimulationInput(classroom, taxBrackets),
    [classroom, taxBrackets],
  );
  const simulationRun = useMemo<SimulationRun>(() => {
    if (b2Active && b2Draft) {
      return {
        mode: "b2_preset",
        input: simulationInput,
        preset: b2Draft.preset,
        medicalStandard: b2Draft.medicalStandard,
      };
    }
    return { mode: "local_full", input: simulationInput };
  }, [b2Active, b2Draft, simulationInput]);
  const [view, setView] = useState<"trend" | "flow">("trend");
  const [requestedLayout, setRequestedLayout] = useState<CompareView>("side");
  const [basis, setBasis] = useState<"baseline" | "before">("baseline");
  const [animateTrendIntro, setAnimateTrendIntro] = useState(true);
  const [position, setPosition] = useState(20);
  const positionRef = useRef(20);
  const year = Math.floor(position);
  const [mode, setMode] = useState<ChartMode>("amount");
  const [speed, setSpeed] = useState(1);
  const [playing, setPlaying] = useState(false);
  const [settingsGroup, setSettingsGroup] = useState<string | null>(null);
  const settingsOpen = settingsGroup !== null;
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
  // 普通模式允许纵向滚动，用户选择的并列、叠加和差值必须如实呈现，不再暗中替换。
  const layout: CompareView = requestedLayout;
  const [hovered, setHovered] = useState<number | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const clearHover = useCallback(() => setHovered(null), []);
  const clearInteraction = useCallback(() => {
    setHovered(null);
    setPinned(null);
  }, []);
  const handleHover = useCallback((group: number | null) => {
    if (!playing) setHovered(group);
  }, [playing]);
  const handlePin = useCallback((group: number) => {
    if (playing) return;
    setPinned(current => current === group ? null : group);
  }, [playing]);
  useEffect(() => {
    // 开场绘制只播放一次；后续切换布局或年份时不再重播整段揭示动画。
    const timer = window.setTimeout(() => setAnimateTrendIntro(false), 2100);
    return () => window.clearTimeout(timer);
  }, []);
  const [question, setQuestion] = useState("lowWealth");
  const [adjustment, setAdjustment] = useState<string | null>(null);
  const [lockHint, setLockHint] = useState(false);
  useEffect(() => {
    if (!lockHint) return;
    const timer = setTimeout(() => setLockHint(false), 3200);
    return () => clearTimeout(timer);
  }, [lockHint]);
  const previousSettings = useRef(CLASSROOM_DEFAULTS);
  const passedPolicy = useRef(new Set<string>());
  const previousWorlds = useRef<WorldFrames | null>(null);
  const awaitingTaxUpdate = useRef(false);
  const [chainHighlights, setChainHighlights] = useState<readonly ConductionNodeId[]>([]);
  const [pulse, setPulse] = useState<string | null>(null);
  useEffect(() => {
    if (!pulse) return;
    const timer = setTimeout(() => setPulse(null), 1000);
    return () => clearTimeout(timer);
  }, [pulse]);
  const backend = useBackendSimulation(loadSimulation, simulationRun);
  // 离线教学曲线只用于开发展示，不读取税率推算税额，也不在正式入口回退。
  const demoSimulation = useMemo<SimulationDataset>(() => ({
    frames: demoWorldFrames(localClassroom),
    source: "demo",
    parameterCapabilities: FRONTEND_FALLBACK_PARAMETER_CAPABILITIES,
  }), [localClassroom]);
  const simulation = b2Active || loadSimulation
    ? backend.sameMode && !backend.failure ? backend.dataset : null
    : import.meta.env.DEV ? demoSimulation : null;
  const placeholderWorlds = useMemo<WorldFrames>(() => ({ baseline: [], intervention: [] }), []);
  const worlds = simulation?.frames ?? placeholderWorlds;
  const parameterCapabilities = simulation?.parameterCapabilities ?? FRONTEND_FALLBACK_PARAMETER_CAPABILITIES;
  const capabilities = useMemo(() => detectWorldCapabilities(worlds), [worlds]);
  const questionOptions = useMemo(() => availableClassQuestions(capabilities.totalAssetsVaries), [capabilities.totalAssetsVaries]);
  const activeQuestion = questionOptions.some(item => item.id === question) ? question : "lowWealth";
  const intervention = classroom.scenario === "baseline" ? null : classroom.intervention;
  const activeQuestionText = intervention === null
    ? "当前选择基准情景，政策始终维持干预前规则。选择 B 或 C 后，可观察政策干预情景与基准情景的差别。"
    : intervention === LAST_YEAR ? "第 50 年末调整，本次仿真期内不会出现调整效果。"
    : activeQuestion === "lowWealth"
      ? "从第 " + (intervention + 1) + " 年开始观察" + (classroom.scenario === "donation" ? "捐赠政策" : "再分配政策") + "，与基准情景相比，低收入组的财富占比有什么不同？"
      : CLASS_QUESTIONS.find(item => item.id === activeQuestion)!.text;
  const current = SCENARIOS.find(item => item.id === classroom.scenario)!;
  const policyStage = classroom.scenario === "donation" && classroom.strength > 0
    && (b2Active || classroom.amount > 0) ? STAGES[2] : STAGES[1];
  const pulseKey = classroom.scenario + "/" + intervention;
  const modificationBaseline = useMemo<ModificationBaseline | undefined>(() => {
    if (!b2Active || !b2Baseline) return undefined;
    return {
      classroom: b2Baseline.classroom,
      taxBrackets: b2Baseline.taxBrackets,
    };
  }, [b2Active, b2Baseline]);
  const medicalModification = useMemo<MedicalStandardModification | undefined>(() => {
    if (!b2Active || !b2Baseline || medicalStandard === undefined) return undefined;
    return { current: medicalStandard, baseline: b2Baseline.medicalStandard };
  }, [b2Active, b2Baseline, medicalStandard]);
  const modificationCounts = useMemo(
    () => countModifiedParameters(
      classroom,
      taxBrackets,
      parameterCapabilities,
      modificationBaseline,
      medicalModification,
    ),
    [classroom, medicalModification, modificationBaseline, parameterCapabilities, taxBrackets],
  );
  const effectiveModified = modificationCounts.effective;
  const unwiredModified = modificationCounts.unwired;
  const interaction = {
    active: hovered ?? pinned, pinned,
    onHover: handleHover,
    onPin: handlePin,
  };
  const selectedGroup = interaction.active ?? 0;
  useEffect(() => {
    const nextWorlds = simulation?.frames ?? null;
    let timer: number | undefined;
    if (nextWorlds && awaitingTaxUpdate.current && previousWorlds.current && previousWorlds.current !== nextWorlds) {
      const changed = simulation?.source === "backend"
        ? detectChangedConductionNodes(previousWorlds.current, nextWorlds, year, selectedGroup)
        : [];
      setChainHighlights(changed);
      awaitingTaxUpdate.current = false;
      if (changed.length > 0) {
        timer = window.setTimeout(() => setChainHighlights([]), 1000);
      }
    }
    if (nextWorlds) previousWorlds.current = nextWorlds;
    return () => {
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [selectedGroup, simulation, year]);
  const dashboard = useRef<HTMLDivElement>(null);
  useEffect(() => { if (dashboard.current) dashboard.current.scrollTop = 0; }, [view, presentation]);
  const showFlow = () => {
    setAnimateTrendIntro(false);
    clearHover();
    setView("flow");
  };
  function updateClassroom(settings: ClassroomSettings) {
    const previous = previousSettings.current;
    if (settings.scenario !== previous.scenario) clearInteraction();
    const notes: string[] = [];
    if (settings.scenario !== previous.scenario && isParameterWired("scenario", parameterCapabilities)) {
      const next = SCENARIOS.find(item => item.id === settings.scenario)!;
      notes.push("干预政策改为 " + next.code + " " + next.label);
    }
    if (settings.strength !== previous.strength && isParameterWired("strength", parameterCapabilities)) {
      notes.push((settings.strength > previous.strength ? "提高了" : "降低了") + "高收入家庭的捐赠力度");
    }
    if (settings.amount !== previous.amount && isParameterWired("amount", parameterCapabilities)) {
      notes.push((settings.amount > previous.amount ? "提高了" : "降低了") + "基准捐赠金额");
    }
    if (settings.intervention !== previous.intervention && isParameterWired("intervention", parameterCapabilities)) {
      notes.push("把政策调整时间改为第 " + settings.intervention + " 年");
    }
    if (notes.length > 0) setAdjustment(notes.join("，"));
    previousSettings.current = settings;
    if (b2Active) {
      setB2Draft(current => current ? { ...current, classroom: settings } : current);
    } else {
      setLocalClassroom(settings);
    }
  }

  function restoreClassroom() {
    const baselineClassroom = b2Active && b2Baseline ? b2Baseline.classroom : CLASSROOM_DEFAULTS;
    const hasWiredChange = (Object.keys(CLASSROOM_DEFAULTS) as (keyof ClassroomSettings)[])
      .some(key => isParameterWired(key, parameterCapabilities) && classroom[key] !== baselineClassroom[key]);
    updateClassroom({ ...baselineClassroom });
    if (hasWiredChange) {
      setAdjustment(b2Active ? "恢复了 课堂试用方案的基准设置" : "恢复了默认设置");
    }
    setResetCount(count => count + 1);
  }

  function updateTaxBrackets(next: TaxBracket[]) {
    const changes: string[] = [];
    next.forEach((bracket, index) => {
      if (
        bracket.rate !== taxBrackets[index].rate
        && isParameterWired(taxRateCapabilityKey(index), parameterCapabilities)
      ) {
        changes.push("第 " + (index + 1) + " 档所得税税率");
      }
      if (
        index < DEFAULT_TAX_BRACKETS.length - 1
        && bracket.upTo !== taxBrackets[index].upTo
        && isParameterWired(taxLimitCapabilityKey(index), parameterCapabilities)
      ) {
        changes.push("第 " + (index + 1) + " 档累计收入上限");
      }
    });
    if (changes.length > 0) {
      awaitingTaxUpdate.current = true;
      setAdjustment("在专业设置中调整了" + changes.join("、"));
    }
    if (b2Active) {
      setB2Draft(current => current
        ? { ...current, taxBrackets: cloneTaxBrackets(next) }
        : current);
    } else {
      setLocalTaxBrackets(cloneTaxBrackets(next));
    }
  }

  function updateMedicalStandard(value: number): string | void {
    if (!b2Active || !b2Baseline || medicalStandard === undefined) {
      return "医保支持标准只能在 B2 工程模式中修改。";
    }
    if (!Number.isFinite(value) || value < 0) {
      return "医保支持标准必须是非负有限数值。";
    }
    const changed = value !== medicalStandard;
    setB2Draft(current => current ? { ...current, medicalStandard: value } : current);
    if (changed && value !== b2Baseline.medicalStandard
      && isParameterWired("medical_standard", parameterCapabilities)) {
      setAdjustment("在专业设置中调整了医保支持标准");
    }
  }

  function restoreAllInputs() {
    if (b2Active && b2Baseline && b2Draft) {
      const hasClassroomChange = (Object.keys(CLASSROOM_DEFAULTS) as (keyof ClassroomSettings)[])
        .some(key => classroom[key] !== b2Baseline.classroom[key]);
      const hasTaxChange = taxBrackets.some((bracket, index) => {
        const baselineBracket = b2Baseline.taxBrackets[index];
        return baselineBracket !== undefined
          && (bracket.rate !== baselineBracket.rate
            || (index < DEFAULT_TAX_BRACKETS.length - 1 && bracket.upTo !== baselineBracket.upTo));
      });
      const hasMedicalChange = medicalStandard !== b2Baseline.medicalStandard;
      previousSettings.current = b2Baseline.classroom;
      if (hasTaxChange) awaitingTaxUpdate.current = true;
      setB2Draft(current => current ? {
        ...current,
        classroom: { ...b2Baseline.classroom },
        taxBrackets: cloneTaxBrackets(b2Baseline.taxBrackets),
        medicalStandard: b2Baseline.medicalStandard,
      } : current);
      setResetCount(count => count + 1);
      if (hasClassroomChange || hasTaxChange || hasMedicalChange) {
        setAdjustment("恢复了 课堂试用方案的基准设置");
      }
      return;
    }
    const hasWiredTaxChange = taxBrackets.some((bracket, index) => {
      const rateChanged = bracket.rate !== DEFAULT_TAX_BRACKETS[index].rate
        && isParameterWired(taxRateCapabilityKey(index), parameterCapabilities);
      const limitChanged = index < DEFAULT_TAX_BRACKETS.length - 1
        && bracket.upTo !== DEFAULT_TAX_BRACKETS[index].upTo
        && isParameterWired(taxLimitCapabilityKey(index), parameterCapabilities);
      return rateChanged || limitChanged;
    });
    if (hasWiredTaxChange) awaitingTaxUpdate.current = true;
    restoreClassroom();
    setLocalTaxBrackets(cloneTaxBrackets(DEFAULT_TAX_BRACKETS));
    if (hasWiredTaxChange) setAdjustment("恢复了默认设置");
  }

  function stopCatalogRequest() {
    catalogSequence.current += 1;
    catalogAbort.current?.abort();
    catalogAbort.current = null;
  }

  function selectLocalMode() {
    setAdjustment(null);
    stopCatalogRequest();
    setDataMode("local_full");
    previousSettings.current = localClassroom;
    setCatalog(current => current.status === "loading"
      ? { ...current, status: current.preset ? "ready" : "idle", error: null }
      : current);
  }

  async function selectB2Preset() {
    // 重复点击当前数据源不应丢弃课堂草稿。目录变化或请求失败后仍可重新选择。
    if (catalog.status === "loading" || (b2Active && catalog.status === "ready" && !backend.failure)) return;
    if (!loadSimulation || !loadPresetCatalog) {
      setCatalog(current => ({
        ...current,
        status: "error",
        error: "当前入口没有同时注入仿真与目录读取能力，无法选择 B2 工程预设。请使用生产前端或可访问 /api/presets 与 /api/compare/preset 的 5.4B 服务。",
      }));
      return;
    }
    catalogAbort.current?.abort();
    const requestId = ++catalogSequence.current;
    const controller = new AbortController();
    catalogAbort.current = controller;
    setCatalog(current => ({ ...current, status: "loading", error: null }));
    try {
      const payload = await loadPresetCatalog(controller.signal);
      const preset: B2Preset = readB2Preset(payload);
      if (requestId !== catalogSequence.current || controller.signal.aborted) return;
      const draft = createB2Draft(preset);
      setAdjustment(null);
      setB2Draft(draft);
      setDataMode("b2_preset");
      previousSettings.current = draft.classroom;
      setCatalog({ status: "ready", preset, metadata: preset, error: null });
      setResetCount(count => count + 1);
    } catch (error) {
      if (requestId !== catalogSequence.current || controller.signal.aborted) return;
      const metadata = error instanceof B2PresetError ? error.metadata : null;
      setCatalog(current => ({
        status: "error",
        preset: current.preset,
        metadata: metadata ?? current.metadata,
        error: error instanceof Error ? error.message : String(error),
      }));
    }
  }

  function openSettings(group: string) {
    setPlaying(false);
    setSettingsGroup(group);
  }

  const selectYear = useCallback((next: number) => {
    setPlaying(false);
    clearHover();
    const bounded = clampTimelinePosition(next);
    const previous = positionRef.current;
    positionRef.current = bounded;
    setPosition(bounded);
    if (intervention !== null && crossesPolicyBoundary(previous, bounded, intervention) && !passedPolicy.current.has(pulseKey)) {
      passedPolicy.current.add(pulseKey);
      setPulse(pulseKey);
    }
  }, [clearHover, intervention, pulseKey]);

  const togglePlayback = useCallback(() => {
    if (positionRef.current === LAST_YEAR) {
      clearInteraction();
      positionRef.current = 0;
      setPosition(0);
      setPlaying(true);
      return;
    }
    if (!playing) clearInteraction();
    setPlaying(current => !current);
  }, [clearInteraction, playing]);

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
      if (intervention !== null && crossesPolicyBoundary(current, next, intervention) && !passedPolicy.current.has(pulseKey)) {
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

  if (!simulation || !simulation.frames) {
    const failure = loadSimulation ? backend.failure : null;
    const failed = loadSimulation && backend.phase === "error";
    const guidance = failure?.kind === "validation" ? "参数设置不符合要求，请检查对应参数。"
      : failure?.kind === "busy" ? "后端计算名额暂时已满，当前计算任务较多，请稍后重试。"
        : failure?.kind === "timeout" ? "本次计算超时，请重试或减少计算规模。"
          : failure?.kind === "network" ? "暂时无法连接计算服务，请检查连接。"
            : "后端计算出现异常，请重新尝试。";
    return (
      <div className="instrument" data-theme={theme} data-presentation={presentation || undefined}>
        <header className="topbar">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
            <span>三次分配实验台</span>
            {failed ? <DataSourceBadge source="unavailable" />
              : loadSimulation ? <span className="source-badge" role="status">正在计算</span>
                : <DataSourceBadge source="unavailable" />}
          </div>
        </header>
        <main className="workspace">
          <DataModeSelector mode={dataMode} catalog={catalog} onLocal={selectLocalMode} onB2={() => void selectB2Preset()} />
          <section className="module" role={failed ? "alert" : "status"} style={{ gridColumn: "1 / -1", padding: "32px" }}>
            <h1>{failed
              ? "后端计算失败"
              : loadSimulation
                ? backend.waitingForPrevious ? "等待前一次计算结束" : "正在计算课堂结果"
                : "数据不可用"}</h1>
            {failed ? <>
              <p>{guidance}未切换到演示数据。</p>
              <details><summary>错误详情</summary>{failure?.message} {failure?.code} {failure?.status}</details>
              <button className="button" onClick={restoreAllInputs}>恢复基准参数</button>
              <p><button className="button" type="button" onClick={backend.retry}>重试当前参数</button></p>
            </> : loadSimulation ? <>
              <p>{backend.waitingForPrevious
                ? "当前计算结束后只会提交最后一次选择，请稍候。"
                : b2Active
                ? "正在核对课堂试用方案并计算双情景结果。"
                : "正在连接后端模型并计算双情景结果。"}</p>
              <p>请稍候，首次计算完成后会显示两条情景的年度结果。</p>
            </> : <>
              <p>当前构建未注入真实后端 loader，未生成政策效果、实验结论或传导链结论。</p>
              <p>请在可连接后端的环境打开，或开发模式下使用带明确标识的演示数据。</p>
            </>}
          </section>
        </main>
      </div>
    );
  }

  const frames = worlds.intervention;
  const frame = frames[year];
  const submitted = !backend.stale && simulationRun.mode === "b2_preset"
    ? buildPresetComparisonRequest(simulationRun.input, simulationRun.preset, simulationRun.medicalStandard)
    : undefined;
  const request = JSON.stringify(submitted);
  const overrides: PresetPolicyOverrides | undefined = submitted?.policy ??
    (!backend.stale && loadSimulation && simulationRun.mode === "local_full" && intervention !== null
      ? localPolicyChanges(simulationRun.input) : undefined);
  const unchanged = overrides && Object.keys(overrides).length === 0;
  const beforePolicy = intervention !== null && intervention < LAST_YEAR && year <= intervention;
  const guidance = intervention === null || !overrides || intervention === LAST_YEAR ? null
    : !b2Active && classroom.scenario === "donation" && classroom.amount === 0
      ? "基准捐赠金额为 0，调节倍数不会改变捐赠额。请先设置正金额。"
    : unchanged ? classroom.scenario === "donation"
      ? "政策参数与基准相同。请调节捐赠强度，或修改税率。"
      : b2Active ? "政策参数与基准相同。请调整所得税或医保标准。" : "政策参数与基准相同。请在专业设置中调整所得税。"
    : beforePolicy ? "当前第 " + year + " 年，调整尚未生效。" : null;
  const totalComparison = overrides && !unchanged && intervention !== null && year > intervention
    ? "本年家庭" + wealthLabel(frame) + "较基准" + differenceText(
      quantizeDifference(totalWan(frame), totalWan(worlds.baseline[year]), DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep),
      "万元", "signed")
    : null;
  const previewHint = intervention === LAST_YEAR ? "仿真期内不生效" : totalComparison ?? guidance;
  const resultPanels = (
    <div className="result-row">
      <PolicyComparison frames={worlds} year={year} intervention={intervention}
        basis={basis} onBasis={setBasis} onYear={selectYear}
        reducedMotion={reducedMotion} active={interaction.active}
        capabilities={capabilities} />
      <ExperimentObservation funding={simulation.funding} frames={worlds} year={year} intervention={intervention} adjustment={adjustment}
        capabilities={capabilities} />
    </div>
  );

  return (
    <div className="instrument" data-theme={theme} data-presentation={presentation || undefined} data-motion={reducedMotion ? "reduced" : undefined}>
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span><span>三次分配实验台</span>
          {simulation.source === "demo" && <span className="demo-badge">开发预览 · 演示数据</span>}
          <DataSourceBadge source={simulation.source} />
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
        <div className="workspace-head">
          <DataModeSelector request={request} mode={dataMode} catalog={catalog} onLocal={selectLocalMode} onB2={() => void selectB2Preset()} />
          <section className="classroom-context" aria-label="当前课堂情景">
            <div className="scenario-strip">
              <strong className="current-scenario">政策干预情景：{current.code} {current.label}</strong>
              <button type="button" className="baseline-scenario" aria-pressed={true}
                title="锁定基准情景：维持干预前规则，政策始终不调整。课堂参数只改变政策干预情景。"
                onClick={() => setLockHint(true)}>
                <i aria-hidden="true" />基准情景<small>维持干预前规则</small><span className="lock-mark">已锁定</span>
              </button>
              {lockHint && <span className="lock-hint" role="status">基准情景已锁定，不随政策参数变化</span>}
              <strong className="context-year">第 {year} 年</strong>
              <CustomParameterBadge classroom={classroom} taxBrackets={taxBrackets} capabilities={parameterCapabilities}
                baseline={modificationBaseline} medicalStandard={medicalModification} />
              {view === "trend" && <div className="segmented layout-switch" role="group" aria-label="视图布局">
                {([["side", "并列"], ["overlay", "叠加"], ["effect", "差值"]] as const).map(([id, label]) => (
                  <button key={id} type="button" data-layout={id} aria-pressed={requestedLayout === id}
                    onClick={() => { clearHover(); setRequestedLayout(id); if (id === "effect") setView("trend"); }}>{label}</button>
                ))}
              </div>}
              <div className="segmented view-switch" role="group" aria-label="主图视图">
                <button type="button" data-view="trend" aria-pressed={view === "trend"} onClick={() => { clearHover(); setView("trend"); }}>财富趋势</button>
                <button type="button" data-view="flow" aria-pressed={view === "flow"} onClick={showFlow}>资金流</button>
              </div>
            </div>
            <div className="classroom-question">
              <p><span>{guidance ? "操作提示" : "课堂问题"}</span> {guidance ?? activeQuestionText.replace("总资产", wealthLabel(frame))}</p>
              <select aria-label="切换课堂问题" value={activeQuestion} onChange={event => setQuestion(event.target.value)}>
                {questionOptions.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
              </select>
            </div>
            {overrides && intervention !== null && <p className="policy-summary" role="status">
              第 {intervention} 年末调整 · {intervention === LAST_YEAR ? "期内不生效" : "第 " + (intervention + 1) + " 年起对照基准"}
              {" · 税率"}{overrides.rates ? "已调整" : "维持基准"} · 门槛{overrides.thresholds ? "已调整" : "维持基准"}
              {b2Active && (" · 医保" + (overrides.medical_standard === undefined ? "维持基准" : overrides.medical_standard + " 元/户/年"))}
              {" · 捐赠强度"}{overrides.intensity === undefined ? "维持基准" : overrides.intensity + " 倍"}
              {!unchanged && beforePolicy && <button type="button" className="button"
                onClick={() => selectYear(intervention + 1)}>查看第 {intervention + 1} 年</button>}
              {totalComparison && <strong> · {totalComparison}</strong>}
            </p>}
          </section>
        </div>
        <div ref={dashboard} className="dashboard">
          {!presentation &&
            <ClassroomControls settings={classroom} dataMode={dataMode}
              baselineStrength={b2Active && b2Baseline ? b2Baseline.classroom.strength : CLASSROOM_DEFAULTS.strength}
              resetCount={resetCount} onChange={updateClassroom}
              onReset={restoreAllInputs} onProfessional={openSettings} />}
          <section className="charts" aria-label="联动图表" data-view={view}>
            {backend.stale ? <p role="status" className="module">{backend.waitingForPrevious ? "等待前一次计算结束，随后仅计算最新选择。" : "正在重新计算当前参数…"}</p> : view === "flow" ? (
              <Mechanism worlds={worlds} year={year} layout={layout} classroom={classroom} theme={theme}
                reducedMotion={reducedMotion} interaction={interaction} pulseKey={pulse === pulseKey ? pulseKey : null}
                funding={simulation?.funding} />
            ) : <>
              <TrendChart worlds={worlds} layout={layout} year={year} position={position} mode={mode} theme={theme}
                animateIntro={animateTrendIntro}
                intervention={intervention} policyPath={intervention === null ? null : policyStage.path.join(" → ")}
                pulse={pulse === pulseKey} playing={playing} reducedMotion={reducedMotion} fontScale={chartFontScale}
                interaction={interaction} onYear={selectYear} onMode={next => { clearHover(); setMode(next); }} />
            <div className="detail-grid">
              <WealthChart worlds={worlds} year={year} progress={reducedMotion ? 0 : snapshotProgress(position, intervention)}
                  layout={layout} theme={theme} interaction={interaction} playing={playing} />
              <HouseholdChart worlds={worlds} year={year} progress={reducedMotion ? 0 : snapshotProgress(position, intervention)}
                  layout={layout} theme={theme} interaction={interaction} playing={playing} />
            </div>
              <details className="balance-sheet module">
                <summary>专业读数 · 第 {year} 年家庭资产负债</summary>
                {[frames[year], worlds.baseline[year]].map((f, i) => <p key={i}>
                  {i ? "基准情景" : "政策干预情景"} · 总资产 {(f.totalAssets / 10000).toFixed(2)} 亿元
                  {typeof f.totalNetWealthWan === "number" && <> · 负债 {((f.totalAssets - f.totalNetWealthWan) / 10000).toFixed(2)} 亿元 · 净财富 {(f.totalNetWealthWan / 10000).toFixed(2)} 亿元</>}
                </p>)}
              </details>
              {presentation ? resultPanels : (
                <details className="result-disclosure">
                  <summary>
                    <span>政策效果与实验观察</span>
                    <small>第 {year} 年 · 展开查看逐项指标、年度变化与自动观察</small>
                  </summary>
                  {resultPanels}
                </details>
              )}

            </>}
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
              {intervention !== null && <button type="button" className="policy-marker" title={policyTimingHint(intervention)}
                aria-label={"跳到政策调整时间 第 " + intervention + " 年。 " + policyTimingHint(intervention)} onClick={() => selectYear(intervention)}>
                <span>第 {intervention} 年末调整</span>
              </button>}
            </div>
            <div className="time-ticks" aria-hidden="true">{[0, 10, 20, 30, 40, LAST_YEAR].map(tick => <span key={tick}>{tick} 年</span>)}</div>
          </div>
        </section>
      </main>
      {settingsGroup !== null && <Settings wealthName={wealthLabel(frame)} initialGroup={settingsGroup} classroom={classroom} taxBrackets={taxBrackets}
        effectiveModified={effectiveModified} unwiredModified={unwiredModified}
        resetCount={resetCount} onClassroom={updateClassroom} onTaxBrackets={updateTaxBrackets}
        onRestore={restoreAllInputs} onClose={() => setSettingsGroup(null)}
        source={simulation.source} capabilities={capabilities} parameterCapabilities={parameterCapabilities}
        worlds={worlds} year={year} selectedGroup={selectedGroup} changedNodes={chainHighlights}
        mode={dataMode}
        baselineClassroom={b2Active && b2Baseline ? b2Baseline.classroom : CLASSROOM_DEFAULTS}
        baselineTaxBrackets={b2Active && b2Baseline ? b2Baseline.taxBrackets : DEFAULT_TAX_BRACKETS}
        medicalStandard={medicalStandard}
        baselineMedicalStandard={b2Active && b2Baseline ? b2Baseline.medicalStandard : undefined}
        onMedicalStandard={updateMedicalStandard}
        pending={backend.stale} preview={backend.stale ? "正在计算" : "第 " + year + " 年 · 低收入组财富占比 " + formatShare(frame.groups[0].wealthShare)
          + (previewHint ? " · " + previewHint : "")}
      />}
    </div>
  );
}
