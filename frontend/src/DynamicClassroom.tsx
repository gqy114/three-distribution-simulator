import { apiBaseUrl } from "./domain/comparisonApi";
import { FiscalFlow, flowPeak } from "./FiscalFlow";
import { ClassroomControls } from "./ClassroomControls";
import { SCENARIOS } from "./data";
import type { ClassroomSettings } from "./data";
import { ClassroomTimeline } from "./ClassroomTimeline";
import { useEffect, useMemo, useRef, useState } from "react";
import { HouseholdChart, WealthChart } from "./DistributionCharts";
import { TrendChart } from "./TrendChart";
import type { ChartMode, CompareView, Theme } from "./data";
import { adaptDynamic, verifyCatalog } from "./domain/dynamic";
import type { Catalog, Policy, ResponseB3, View } from "./domain/dynamic";
import { LAST_YEAR, snapshotProgress, policyTimingHint } from "./domain/timeline";
import { useReducedMotion } from "./visuals";

const endpoint = String(import.meta.env.VITE_B3_API_BASE_URL || apiBaseUrl()).replace(/\/+$/, "") + "/api/research/";
async function load(signal: AbortSignal, request: Policy | null) {
  const catalogResponse = await fetch(endpoint + "presets/b3", {signal});
  if (!catalogResponse.ok) throw new Error();
  const catalog: Catalog = await catalogResponse.json();
  verifyCatalog(catalog);
  const query = request ?? { intervention_year: catalog.defaults.intervention_year, policy: {} };
  const response = await fetch(endpoint + "compare/b3", { method: "POST", signal,
    headers: {"Content-Type":"application/json"}, body: JSON.stringify({...query, grouping:"D_prime",
      preset_id:catalog.preset_id, preset_version:catalog.preset_version}) });
  if (!response.ok) throw new Error(String(response.status));
  const data: ResponseB3 = await response.json();
  return { ...adaptDynamic(data, catalog, query), catalog, query };
}
type Result = Awaited<ReturnType<typeof load>>;

export function DynamicClassroom() {
  const [task, setTask] = useState<{request: Policy | null}>({request:null});
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [view, setView] = useState<View>("groups");
  const [position, setPosition] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [pending, setPending] = useState(true);
  const [settings, setSettings] = useState<ClassroomSettings | null>(null);
  const [professional, setProfessional] = useState<Policy["policy"]>({});
  const [field, setField] = useState("");
  const [resetCount, setResetCount] = useState(0);
  const [mode, setMode] = useState<ChartMode>("amount");
  const [layout, setLayout] = useState<CompareView>("side");
  const [theme, setTheme] = useState<Theme>("console");
  const [pin, setPin] = useState<number|null>(null);
  const [hover, setHover] = useState<number|null>(null);
  const [speed, setSpeed] = useState(1);
  const dashboard = useRef<HTMLDivElement>(null);
  const charts = useRef<HTMLDivElement>(null);
  const [panel, setPanel] = useState<"trend" | "population" | "flow">("trend");
  const [motion, setMotion] = useState<boolean | null>(null);
  const systemReduced = useReducedMotion();
  const reduced = motion ?? systemReduced;
  function run(request: Policy | null) {
    setPlaying(false); setPending(true); setError(""); setTask({request});
  }
  function change(next: ClassroomSettings, extra = professional) {
    setSettings(next);
    setProfessional(extra);
    const policy = next.scenario === "baseline" ? {} : {...extra};
    if (next.scenario === "donation" && next.strength !== result?.catalog.baseline.intensity) {
      policy.intensity = next.strength;
    }
    run({intervention_year:next.intervention, policy});
  }
  function reset() {
    if (result) setSettings({scenario:"baseline", strength:result.catalog.baseline.intensity,
      intervention:result.catalog.defaults.intervention_year, amount:0});
    setResetCount(n=>n+1);
    setProfessional({});
    setField("");
    run(null);
  }
  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      load(controller.signal, task.request).then(r => {
        if (controller.signal.aborted) return;
        if (!task.request) setSettings({scenario:"baseline", strength:r.catalog.baseline.intensity,
          intervention:r.catalog.defaults.intervention_year, amount:0});
        setResult(r);
        setPending(false);
      }).catch(e => {
        if (!controller.signal.aborted) setError(e.message === "422" ? "请检查政策设置，税率须符合各档顺序和范围。"
          : e.message === "429" ? "计算任务较多，请稍后重试。" : "动态分层服务不可用或数据不符合候选版本，请检查连接。");
      });
    }, task.request ? 350 : 80);
    return () => {clearTimeout(timer); controller.abort();};
  }, [task]);
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setPosition(p => Math.min(LAST_YEAR, p + (reduced ? 1 : .05 * speed))), reduced ? 650 / speed : 32);
    return () => clearInterval(timer);
  }, [playing, reduced, speed]);
  const year = Math.floor(position);
  useEffect(() => { if (year === LAST_YEAR) setPlaying(false); }, [year]);
  const seek = (y:number) => {setPlaying(false); setPosition(y);};
  function togglePlayback() {
    if (year === LAST_YEAR) setPosition(0);
    setPlaying(!playing);
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (field || pending || !result || e.altKey || e.ctrlKey || e.metaKey) return;
      const target = e.target as HTMLElement;
      if (target.closest("input:not(#year), select, textarea")) return;
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        seek(Math.max(0, Math.min(LAST_YEAR, e.key === "ArrowLeft" ? Math.ceil(position)-1 : year+1)));
      } else if (e.code === "Space" && !target.closest("button,a")) {
        e.preventDefault();
        togglePlayback();
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  const intervention = settings?.intervention ?? 0;
  const scenario = SCENARIOS.find(item=>item.id===settings?.scenario);
  const policy = result?.query.policy;
  const changed = policy && Object.keys(policy).length > 0;
  const base = result?.catalog.baseline;
  const worlds = result?.[view];
  const peak = useMemo(()=>result ? flowPeak(result.data.baseline,result.data.intervention) : 0,[result]);
  const interaction = {active: pin ?? hover, pinned:pin, onHover:setHover,
    onPin:(index:number) => setPin(p => p === index ? null : index)};
  const shared = {year, layout, theme, interaction, playing, progress:snapshotProgress(position, changed ? intervention : null)};
  return <div className="instrument dynamic" data-theme={theme} data-motion={reduced ? "reduced" : undefined}>
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
        <span>三次分配实验台</span>
        <span className="console-status">B3 动态分层实验</span>
      </div>
      <div className="top-actions">
        <span className="console-status" data-playing={playing}><i/>{playing ? "播放中" : "已暂停"}</span>
        <button className="button" aria-pressed={theme==="projection"} onClick={()=>setTheme(theme==="console"?"projection":"console")}>☼ 浅色投影</button>
        <button className="button" aria-pressed={reduced} onClick={()=>setMotion(!reduced)}>◐ 减少动画</button>
        <a className="button" href="?view=fixed">固定分组课堂</a>
      </div>
    </header>
    <main className="workspace">
      {(!result || error) && <section className="module" role="status">{error || "正在计算两种情景…"}
        {error && <><button className="button" onClick={()=>run(task.request)}>重试</button>
          <button className="button" onClick={reset}>恢复基准</button></>}</section>}
      {!error && result && worlds && base && policy && settings && scenario && <>
        <div className="workspace-head">
          <section className="data-mode-panel">
            <div className="data-mode-options">
              <button aria-pressed={view==="groups"} onClick={()=>setView("groups")}>当前收入分层</button>
              <button aria-pressed={view==="initialGroups"} onClick={()=>setView("initialGroups")}>初始家庭追踪</button>
            </div>
            <strong>{worlds.baseline[0].totalHouseholds} 户 · {worlds.baseline[0].groups.reduce((n,g)=>n+g.population!,0)} 人</strong>
            <span>模拟家庭 · 试用参数待教师确认</span>
          </section>
          <section className="classroom-context">
            <div className="scenario-strip">
              <strong className="current-scenario">政策干预情景：{scenario.code} {scenario.label} · 第 {year} 年</strong>
              {panel !== "flow" && <div className="segmented layout-switch" aria-label="对照方式">
                {([["side","并列"],["overlay","叠加"],["effect","差值"]] as const).map(([id,label])=>
                  <button key={id} data-layout={id} aria-pressed={layout===id} onClick={()=>setLayout(id)}>{label}</button>)}
              </div>}
              <div className="segmented view-switch">
                {([["trend","财富趋势"],["population","人口结构"],["flow","资金流"]] as const).map(([id,label])=>
                  <button key={id} data-view={id} aria-pressed={panel===id} onClick={()=>{
                    setPanel(id);
                    requestAnimationFrame(()=>{
                      dashboard.current?.scrollTo({top:0});
                      if (window.innerWidth <= 1024) charts.current?.scrollIntoView({block:"start"});
                    });
                  }}>{label}</button>)}
              </div>
            </div>
            <div className="classroom-question"><p><span>观察视角</span>{view==="groups"
              ? "按家庭人均可支配收入逐年分层。第 0 年是初始组，首年重新分组。"
              : "追踪第 0 年的同一批家庭。各组人数固定，财富随时间变化。"}</p></div>
            <p className="policy-summary" role="status">{pending ? "正在计算最新参数…" : changed
              ? "第 "+intervention+" 年末调整 · "+policyTimingHint(intervention)
                + (policy.rates ? " · 最高税率 "+Number((policy.rates[4]*100).toFixed(1))+"%" : "")
                + (policy.medical_standard !== undefined ? " · 医保 "+policy.medical_standard+" 元/户/年" : "")
                + (policy.intensity !== undefined ? " · 捐赠 "+policy.intensity+" 倍" : "")
              : "两边均使用基准规则 · 选择 B 调整税率或医保，选择 C 调整捐赠强度"}</p>
          </section>
        </div>
        <div className="dashboard" ref={dashboard}>
          <ClassroomControls settings={settings} dataMode="dynamic" baselineStrength={base.intensity}
            resetCount={resetCount} onChange={next=>change(next)} onProfessional={id=>{setPlaying(false);setField(id);}} onReset={reset}/>
          {field && <PolicyDialog field={field} settings={settings} base={base} values={professional}
            close={()=>setField("")} apply={next=>{setField("");change(settings,next);}}/>}
          <div ref={charts} className="charts" data-focus={panel} data-view={panel==="flow"?"flow":"trend"}>
            {pending ? <p className="module">正在计算最新参数…</p> : panel==="flow" ? <div className="dyn-ledger">
              <FiscalFlow peak={peak} row={result.data.intervention[year]} title="政策干预情景"/>
              <FiscalFlow peak={peak} row={result.data.baseline[year]} title="基准情景"/>
              {year > 0 && <p className="flow-scale">箭杆越粗，年度金额越大。两种情景和所有年份共用平方根比例，零值和缺失值不画箭头。医保计提是专项划拨，公益捐赠与到账是同一笔资金的两个环节。</p>}
            </div> : <>
              <TrendChart {...shared} worlds={worlds} mode={mode} position={position} animateIntro={false}
                reducedMotion={reduced} fontScale={1} intervention={changed ? intervention : null}
                policyPath={null} pulse={false} onMode={setMode} onYear={seek}/>
              <div className="detail-grid">
                <WealthChart {...shared} worlds={worlds}/>
                <HouseholdChart {...shared} worlds={worlds}/>
              </div>
            </>}
          </div>
        </div>
        {!pending && <ClassroomTimeline position={position} intervention={changed ? intervention : null} speed={speed}
          playing={playing} setSpeed={setSpeed} togglePlayback={togglePlayback} selectYear={seek}/>}
      </>}
    </main>
  </div>;
}

function PolicyDialog({field, settings, base, values, close, apply}: {
  field: string; settings: ClassroomSettings; base: Catalog["baseline"]; values: Policy["policy"];
  close: () => void; apply: (next: Policy["policy"]) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(()=>{
    const node = dialog.current!;
    node.showModal();
    return ()=>node.close();
  },[]);
  const tax = field==="tax";
  const editable = tax || field==="medical" || field==="social";
  const title = tax ? "最高边际税率" : editable ? "医保给付标准" : field==="growth" ? "劳动与资产收益" : "公益捐赠";
  return <dialog className="policy-dialog" aria-label={title} ref={dialog} onCancel={close}>
    <form onSubmit={e=>{
      e.preventDefault();
      if (!editable) return close();
      const number = Number(new FormData(e.currentTarget).get("value"));
      const next = {...values};
      if (tax) {
        if (Math.abs(number - base.rates[4]*100)<1e-8) delete next.rates;
        else next.rates = [...base.rates.slice(0,4),number/100];
      } else if (number===base.medical_standard) delete next.medical_standard;
      else next.medical_standard = number;
      apply(next);
    }}>
      <h2>{title}</h2>
      {editable ? <>
        <label className="number-field"><input aria-label={title} name="value" required type="number"
          min={tax ? base.rates[3]*100 : 0} max={tax ? 100 : undefined} step={tax ? 0.1 : 1}
          defaultValue={tax ? (values.rates ?? base.rates)[4]*100 : values.medical_standard ?? base.medical_standard}/>
          {tax ? "%" : "元/户/年"}</label>
        <p>基准 {tax ? base.rates[4]*100+"%" : base.medical_standard+" 元/户/年"} · {policyTimingHint(settings.intervention)}</p>
        <button className="button" type="submit">应用调整</button>
      </> : <p>{field==="growth" ? "劳动和资产收益来自模型计算。切换分层视角不会改变家庭收入。" :
        "当前捐赠强度为 "+settings.strength+" 倍。请在左侧调节，实际捐赠额由家庭经济状况决定。"}</p>}
      <button className="button" type="button" onClick={close}>关闭</button>
    </form>
  </dialog>;
}
