import type { CSSProperties } from "react";
import { SettingNumber } from "./SettingNumber";
import { CLASSROOM_FIELDS } from "./settingsData";
import { LAST_YEAR, SCENARIOS } from "./data";
import type { ClassroomSettings } from "./data";
import type { SimulationMode } from "./domain/simulationRun";

const POLICY_STEPS = [
  { id: "growth", label: "劳动与资产收益" },
  { id: "tax", label: "所得税" },
  { id: "social", label: "社保医保支持" },
  { id: "donation", label: "公益捐赠" },
];

export function ClassroomControls({ settings, dataMode, baselineStrength, onChange, onReset, onProfessional, resetCount }: {
  settings: ClassroomSettings;
  dataMode: SimulationMode | "dynamic";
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
  const presetMode = dataMode !== "local_full";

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
            ? CLASSROOM_FIELDS.strength.help + (presetMode ? " 当前方案基准为 " + baselineStrength + " 倍。" : "")
            : "切换到 C 情景后，可观察捐赠力度的影响。"}</p>
        </section>
        {(presetMode ? (["intervention"] as const) : (["amount", "intervention"] as const)).map(key => {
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
        {presetMode && settings.scenario !== "baseline" && <div className="quick-settings">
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
          title={presetMode ? "恢复 课堂试用方案的基准设置" : "恢复当前样本的基准参数"} onClick={onReset}>
          {presetMode ? "恢复基准" : "恢复默认设置"}
        </button>
      </div>
    </aside>
  );
}
