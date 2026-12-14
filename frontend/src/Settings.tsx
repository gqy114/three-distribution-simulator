import { useEffect, useRef } from "react";
import { CLASSROOM_DEFAULTS, SCENARIOS, TAX_RATES } from "./data";
import type { ClassroomSettings, Scenario } from "./data";
import { SettingNumber } from "./SettingNumber";
import { DEFAULT_RATES, SCENARIO_OPTIONS_LABEL, SETTINGS_GROUPS } from "./settingsData";

const statuses = { confirmed: "已确认", teaching: "教学假设", pending: "待校准" };
const defaultScenario = SCENARIOS.find(option => option.id === CLASSROOM_DEFAULTS.scenario)!;

type Props = {
  classroom: ClassroomSettings;
  rates: Readonly<Record<string, number>>;
  onClassroom: (settings: ClassroomSettings) => void;
  onRate: (key: string, value: number) => void;
  onRestore: () => void;
  onClose: () => void;
  modified: number;
  resetCount: number;
  initialGroup: string;
  preview: string;
};

export function Settings({ classroom, rates, onClassroom, onRate, onRestore, onClose, modified, resetCount, initialGroup, preview }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const element = dialog.current;
    if (!element || element.open) return;
    element.showModal();
    if (initialGroup) {
      const summary = element.querySelector<HTMLElement>("#settings-group-" + initialGroup + " summary");
      summary?.focus({ preventScroll: true });
      summary?.scrollIntoView({ block: "start" });
    }
  }, [initialGroup]);

  function updateRate(key: string, value: number) {
    const index = Number(key.slice(3));
    const previous = index > 0 ? rates["tax" + (index - 1)] : -Infinity;
    const next = index < TAX_RATES.length - 1 ? rates["tax" + (index + 1)] : Infinity;
    if (value <= previous || value >= next) {
      const limits = [
        Number.isFinite(previous) && "高于前一档的 " + previous + "%",
        Number.isFinite(next) && "低于后一档的 " + next + "%",
      ].filter(Boolean).join("，并");
      return "本档税率须" + limits + "。";
    }
    onRate(key, value);
  }

  return (
    <dialog id="settings" ref={dialog} aria-labelledby="settings-title" onClose={onClose}>
      <header className="drawer-header">
        <div>
          <h2 id="settings-title">专业设置</h2>
          <p className="modified-count" role="status">已修改 {modified} 项</p>
        </div>
        <div className="drawer-actions">
          <button id="restore-all" className="button" type="button" onClick={onRestore}>全部恢复默认</button>
          <button className="button close" id="close-settings" type="button" onClick={() => dialog.current?.close()}>关闭</button>
        </div>
      </header>
      <div className="drawer-intro">
        <p className="drawer-note">专业设置用于教师和专业用户在有依据的范围内调整模型假设；未经确认的参数属于教学假设，不代表现实统计。</p>
        <div className="settings-preview"><strong>图表当前读数</strong><span>{preview}</span></div>
      </div>
      <div className="drawer-body">
        <div id="settings-groups">
          {SETTINGS_GROUPS.map((group, index) => (
            <details key={group.id} id={"settings-group-" + group.id} open={group.id === initialGroup || undefined}>
              <summary><strong>{index + 1}　{group.title}</strong><small>{group.description}</small></summary>
              {group.id === "tax" && <p className="helper tax-note">各档税率必须依次升高。此处记录税率配置，课堂曲线仍由所选教学情景计算。</p>}
              {group.items.map(item => {
                const id = "pro-" + item.key;
                const numericKey = item.kind === "number" ? item.classroomKey : undefined;
                const current = item.kind === "number" ? (numericKey ? classroom[numericKey] : rates[item.key]) : undefined;
                const changed = item.kind === "scenario" ? classroom.scenario !== CLASSROOM_DEFAULTS.scenario
                  : item.kind === "number" && current !== item.value;
                const update = (value: number) => numericKey ? onClassroom({ ...classroom, [numericKey]: value }) : updateRate(item.key, value);
                const range = item.kind === "number" ? item.min + "～" + item.max + " " + item.unit
                  : item.kind === "scenario" ? SCENARIO_OPTIONS_LABEL : "未设定";
                const defaultValue = item.kind === "scenario" ? defaultScenario.code + " " + defaultScenario.label
                  : item.kind === "number" ? item.value + " " + item.unit : item.value ?? "未设定";
                return (
                  <div className="parameter" data-modified={changed} key={item.key}>
                    <div className="parameter-heading">
                      <div>
                        {item.kind === "reference" ? <strong>{item.label}</strong> : <label htmlFor={id}>{item.label}</label>}
                        {changed && <span className="modified-dot" role="img" aria-label="已修改" />}
                        <small>{item.technical}</small>
                      </div>
                      <span className="confirmation" data-status={item.status}>{statuses[item.status]}</span>
                    </div>
                    {item.kind === "scenario" ? (
                      <div className="setting-value">
                        <select id={id} value={classroom.scenario} aria-describedby={id + "-basis"}
                          onChange={event => onClassroom({ ...classroom, scenario: event.target.value as Scenario })}>
                          {SCENARIOS.map(option => <option key={option.id} value={option.id}>{option.code} {option.label}</option>)}
                        </select>
                        <button type="button" className="button row-reset" onClick={() => onClassroom({ ...classroom, scenario: CLASSROOM_DEFAULTS.scenario })}>恢复此项默认</button>
                      </div>
                    ) : item.kind === "number" ? (
                      <SettingNumber key={resetCount} id={id} value={current!} label={item.label} unit={item.unit}
                        description={id + "-basis"} min={item.min} max={item.max} step={item.step}
                        onChange={update} onRestore={() => update(item.value)} />
                    ) : (
                      <div className="setting-value">
                        <output aria-label={item.label + "当前值"}>{item.value ?? "未设定"}</output>
                        <button type="button" className="button row-reset" disabled title="此项为只读资料">恢复此项默认</button>
                      </div>
                    )}
                    <dl id={id + "-basis"} className="parameter-basis">
                      <div><dt>默认值</dt><dd>{defaultValue}</dd></div>
                      <div><dt>单位</dt><dd>{item.unit}</dd></div>
                      <div><dt>取值范围</dt><dd>{range}</dd></div>
                      <div><dt>来源</dt><dd>{item.source ?? "待老师提供"}</dd></div>
                    </dl>
                  </div>
                );
              })}
            </details>
          ))}
        </div>
      </div>
    </dialog>
  );
}
