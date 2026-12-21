import { useEffect, useRef } from "react";
import { CLASSROOM_DEFAULTS, SCENARIOS } from "./data";
import type { ClassroomSettings, Scenario, WorldFrames } from "./data";
import { DataSourceBadge } from "./DataSourceBadge";
import type { ConductionNodeId } from "./domain/conduction";
import { DATA_SOURCE_DESCRIPTIONS, DEMO_POPULATION_DESCRIPTION } from "./domain/dataCapabilities";
import type { DataCapabilities, DataSource } from "./domain/dataCapabilities";
import { isParameterWired } from "./domain/parameterCapabilities";
import type { ParameterCapabilities } from "./domain/parameterCapabilities";
import {
  cloneTaxBrackets,
  DEFAULT_TAX_BRACKETS,
  percentToRate,
  rateToPercent,
  TAX_THRESHOLD_UNIT,
  taxLimitCapabilityKey,
  taxRateCapabilityKey,
  validateTaxBrackets,
} from "./domain/taxBrackets";
import type { TaxBracket } from "./domain/taxBrackets";
import type { SimulationMode } from "./domain/simulationRun";
import { SettingNumber } from "./SettingNumber";
import { SCENARIO_OPTIONS_LABEL, SETTINGS_GROUPS } from "./settingsData";
import { TransmissionChain } from "./TransmissionChain";

const statuses = { confirmed: "已确认", teaching: "教学假设", pending: "待校准" };

type Props = {
  classroom: ClassroomSettings;
  taxBrackets: readonly TaxBracket[];
  onClassroom: (settings: ClassroomSettings) => void;
  onTaxBrackets: (brackets: TaxBracket[]) => void;
  onRestore: () => void;
  onClose: () => void;
  effectiveModified: number;
  unwiredModified: number;
  resetCount: number;
  initialGroup: string;
  pending?: boolean;
  preview: string;
  source: DataSource;
  wealthName?: string;
  capabilities: DataCapabilities;
  parameterCapabilities: ParameterCapabilities;
  worlds: WorldFrames;
  year: number;
  selectedGroup: number;
  changedNodes: readonly ConductionNodeId[];
  mode?: SimulationMode;
  baselineClassroom?: ClassroomSettings;
  baselineTaxBrackets?: readonly TaxBracket[];
  medicalStandard?: number;
  baselineMedicalStandard?: number;
  onMedicalStandard?: (value: number) => string | void;
};

export function Settings({
  classroom,
  taxBrackets,
  onClassroom,
  onTaxBrackets,
  onRestore,
  onClose,
  effectiveModified,
  unwiredModified,
  resetCount,
  initialGroup,
  pending,
  preview,
  source,
  wealthName = "总资产",
  capabilities,
  parameterCapabilities,
  worlds,
  year,
  selectedGroup,
  changedNodes,
  mode = "local_full",
  baselineClassroom = CLASSROOM_DEFAULTS,
  baselineTaxBrackets = DEFAULT_TAX_BRACKETS,
  medicalStandard,
  baselineMedicalStandard,
  onMedicalStandard,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const b2Mode = mode === "b2_preset";
  const referenceLabel = b2Mode ? "目录基准" : "初始值";
  const referenceRates = baselineTaxBrackets.map(bracket => bracket.rate);
  const taxIssues = validateTaxBrackets(taxBrackets, referenceRates, referenceLabel);
  const defaultScenario = SCENARIOS.find(option => option.id === baselineClassroom.scenario)!;

  useEffect(() => {
    const element = dialog.current;
    if (!element || element.open) return;
    element.showModal();
    if (initialGroup) {
      const summary = element.querySelector<HTMLElement>(initialGroup === "medical" ? "#pro-medical-standard" : "#settings-group-" + initialGroup + " summary");
      summary?.focus({ preventScroll: true });
      summary?.scrollIntoView({ block: "start" });
    }
  }, [initialGroup]);

  function updateTaxRate(index: number, percent: number) {
    if (!Number.isFinite(percent) || percent < 0 || percent > 100) {
      return "第 " + (index + 1) + " 档税率须在 0%～100% 之间，合法输入范围为 0～100%。";
    }
    const next = cloneTaxBrackets(taxBrackets);
    next[index] = { ...next[index], rate: percentToRate(percent) };
    const issue = validateTaxBrackets(next, referenceRates, referenceLabel)
      .find(item => item.bracket === index
        && (item.field === "rate" || item.field === "rateOrder")
        && item.severity === "error");
    if (issue) return issue.message;
    const orderIssue = validateTaxBrackets(next, referenceRates, referenceLabel)
      .find(item => item.field === "rateOrder" && item.severity === "error");
    if (orderIssue) return orderIssue.message;
    onTaxBrackets(next);
  }

  function updateTaxLimit(index: number, limit: number) {
    if (!Number.isFinite(limit) || limit <= 0) {
      return "累计收入上限须为大于 0 的数值，单位 " + TAX_THRESHOLD_UNIT + "。";
    }
    const next = cloneTaxBrackets(taxBrackets);
    next[index] = { ...next[index], upTo: limit };
    const orderIssue = validateTaxBrackets(next, referenceRates, referenceLabel)
      .find(issue => issue.field === "upTo" && issue.severity === "error");
    if (orderIssue) return orderIssue.message;
    onTaxBrackets(next);
  }

  function clearTaxLimit(index: number) {
    const next = cloneTaxBrackets(taxBrackets);
    next[index] = { ...next[index], upTo: undefined };
    onTaxBrackets(next);
  }

  function taxRowFeedback(index: number, kind: "number" | "taxRate" | "taxLimit" | "scenario" | "reference", changed: boolean, wired: boolean) {
    const messages: string[] = [];
    let tone: "notice" | "warning" | "error" = "notice";
    if (changed && !wired) messages.push("已记录，当前不会改变图表。");
    const fields = kind === "taxRate" ? ["rate", "rateOrder"] : kind === "taxLimit" ? ["upTo"] : [];
    const issues = taxIssues.filter(issue => issue.bracket === index && fields.includes(issue.field));
    if (issues.length > 0) {
      messages.push(issues[0].message);
      tone = issues[0].severity === "error" ? "error" : "warning";
    }
    return { text: messages.join(" ") || null, tone };
  }

  const medicalChanged = medicalStandard !== undefined
    && baselineMedicalStandard !== undefined
    && medicalStandard !== baselineMedicalStandard;

  return (
    <dialog id="settings" ref={dialog} aria-labelledby="settings-title" onClose={onClose}>
      <header className="drawer-header">
        <div>
          <h2 id="settings-title">专业设置</h2>
          <p className="modified-count" role="status">已生效 {effectiveModified} 项 / 暂未接入 {unwiredModified} 项</p>
        </div>
        <div className="drawer-actions">
          <button id="restore-all" className="button" type="button" onClick={onRestore}>
            {b2Mode ? "恢复目录基准" : "全部恢复默认"}
          </button>
          <button className="button close" id="close-settings" type="button" onClick={() => dialog.current?.close()}>关闭</button>
        </div>
      </header>
      <div className="drawer-intro">
        <p className="drawer-note">专业设置用于教师和专业用户在有依据的范围内调整模型假设；未经确认的参数属于教学假设，不代表现实统计。</p>
        {b2Mode && classroom.scenario === "baseline" && <p>基准情景已锁定。选择 B 或 C 后调整税率和医保，选择 C 后调整捐赠强度。</p>}
        <div className="settings-preview"><strong>图表当前读数</strong><span>{preview}</span></div>
      </div>
      <div className="drawer-body">
        <div id="settings-groups">
          {SETTINGS_GROUPS.map((group, index) => (
            <details key={group.id} id={"settings-group-" + group.id} open={group.id === initialGroup || undefined}>
              <summary><strong>{index + 1}　{group.title}</strong><small>{group.description}</small></summary>
              {group.id === "tax" && <p className="helper tax-note">税率输入使用 0%～100% 的百分数，提交时换算为 0～1 比率。门槛界面单位为 {TAX_THRESHOLD_UNIT}，传输时统一换算为元；{b2Mode ? "课堂试用方案使用目录基准值 作为当前模式基准，只发送相对目录基准发生变化的覆盖项；后续按原时钟年增 3% 由后端处理。" : "未知门槛保持未设定，不得以零提交。"}各档税率只允许围绕{b2Mode ? "目录基准" : "初始值"}上下 5 个百分点且必须严格递增；门槛须为有限正数且严格递增。</p>}
              {group.items.map(item => {
                if (b2Mode && (item.key === "amount" || item.key === "benefits")) return null;
                const id = "pro-" + item.key;
                const numericKey = item.kind === "number" ? item.classroomKey : undefined;
                const baselineBracket = item.kind === "taxRate" || item.kind === "taxLimit"
                  ? baselineTaxBrackets[item.bracket]
                  : undefined;
                const baselineValue = item.kind === "number"
                  ? numericKey ? baselineClassroom[numericKey] : item.value
                  : item.kind === "taxRate"
                    ? rateToPercent(baselineBracket!.rate)
                    : item.kind === "taxLimit"
                      ? baselineBracket!.upTo
                      : undefined;
                const current = item.kind === "number"
                  ? numericKey ? classroom[numericKey] : item.value
                  : item.kind === "taxRate"
                    ? rateToPercent(taxBrackets[item.bracket].rate)
                    : item.kind === "taxLimit"
                      ? typeof taxBrackets[item.bracket].upTo === "number"
                        ? taxBrackets[item.bracket].upTo as number
                        : undefined
                      : undefined;
                const changed = item.kind === "scenario"
                  ? classroom.scenario !== baselineClassroom.scenario
                  : item.kind === "reference"
                    ? false
                    : current !== baselineValue;
                const capabilityKey = item.kind === "taxRate"
                  ? taxRateCapabilityKey(item.bracket)
                  : item.kind === "taxLimit"
                    ? taxLimitCapabilityKey(item.bracket)
                    : item.key;
                const wired = isParameterWired(capabilityKey, parameterCapabilities);
                const range = item.kind === "number" || item.kind === "taxRate"
                  ? item.min + "～" + item.max + " " + item.unit
                  : item.kind === "taxLimit"
                    ? "大于 0，" + item.unit
                    : item.kind === "scenario" ? SCENARIO_OPTIONS_LABEL : "未设定";
                const defaultValue = item.kind === "scenario" ? defaultScenario.code + " " + defaultScenario.label
                  : item.kind === "number" || item.kind === "taxRate" ? baselineValue + " " + item.unit
                    : item.kind === "taxLimit" ? (baselineValue ?? "未设定")
                      : item.value ?? "未设定";
                const feedback = item.kind === "taxRate" || item.kind === "taxLimit"
                  ? taxRowFeedback(item.bracket, item.kind, changed, wired)
                  : {
                    text: changed && !wired ? "已记录，当前不会改变图表。" : null,
                    tone: item.kind === "scenario" ? "notice" as const : undefined,
                  };
                return (
                  <div className="parameter" data-modified={changed} data-wired={wired} key={item.key}>
                    <div className="parameter-heading">
                      <div>
                        {item.kind === "reference" ? <strong>{item.label}</strong> : <label htmlFor={id}>{item.label}</label>}
                        {changed && <span className="modified-dot" role="img" aria-label="已修改" />}
                        <small>{item.technical}</small>
                      </div>
                      <div className="parameter-statuses">
                        <span className="confirmation" data-status={item.status}>{statuses[item.status]}</span>
                        <span className="wired-status" data-wired={wired}>{wired ? "已接入" : "暂不影响曲线"}</span>
                      </div>
                    </div>
                    {item.kind === "scenario" ? (
                      <div className="setting-value">
                        <select id={id} value={classroom.scenario} aria-describedby={id + "-basis"}
                          onChange={event => onClassroom({ ...classroom, scenario: event.target.value as Scenario })}>
                          {SCENARIOS.map(option => <option key={option.id} value={option.id}>{option.code} {option.label}</option>)}
                        </select>
                        <button type="button" className="button row-reset" onClick={() => onClassroom({ ...classroom, scenario: baselineClassroom.scenario })}>恢复此项默认</button>
                      </div>
                    ) : item.kind === "number" || item.kind === "taxRate" || item.kind === "taxLimit" ? (
                      <SettingNumber key={item.key + "-" + resetCount} id={id} value={current} label={item.label} unit={item.unit}
                        disabled={b2Mode && (classroom.scenario === "baseline" || (item.key === "strength" && classroom.scenario !== "donation"))}
                        description={id + "-basis"} min={item.min} max={item.max} step={item.step}
                        required={item.kind !== "taxLimit"}
                        validate={item.kind === "taxRate"
                          ? value => Number.isFinite(value) && value >= 0 && value <= 100
                            ? null
                            : "第 " + (item.bracket + 1) + " 档税率须在 0%～100% 之间，合法输入范围为 0～100%。"
                          : item.kind === "taxLimit"
                            ? value => Number.isFinite(value) && value > 0
                              ? null
                              : "累计收入上限须为大于 0 的数值，单位 " + TAX_THRESHOLD_UNIT + "。"
                            : undefined}
                        feedback={feedback.text} feedbackTone={feedback.tone}
                        onEmpty={item.kind === "taxLimit" ? () => clearTaxLimit(item.bracket) : undefined}
                        onChange={value => {
                          if (item.kind === "taxRate") return updateTaxRate(item.bracket, value);
                          if (item.kind === "taxLimit") return updateTaxLimit(item.bracket, value);
                          if (numericKey) return onClassroom({ ...classroom, [numericKey]: value });
                        }}
                        onRestore={() => {
                          if (item.kind === "taxLimit") {
                            return baselineBracket!.upTo === undefined
                              ? clearTaxLimit(item.bracket)
                              : updateTaxLimit(item.bracket, baselineBracket!.upTo as number);
                          }
                          if (item.kind === "taxRate") {
                            return updateTaxRate(item.bracket, rateToPercent(baselineBracket!.rate));
                          }
                          if (numericKey) {
                            return onClassroom({ ...classroom, [numericKey]: baselineClassroom[numericKey] });
                          }
                        }} />
                    ) : (
                      <div className="setting-value">
                        <output aria-label={item.label + "当前值"}>{item.value ?? "未设定"}</output>
                        <button type="button" className="button row-reset" disabled title="此项为只读资料">恢复此项默认</button>
                      </div>
                    )}
                    {item.kind === "scenario" && feedback.text &&
                      <p className="field-feedback" data-tone={feedback.tone} role="status">{feedback.text}</p>}
                    <dl id={id + "-basis"} className="parameter-basis">
                      <div><dt>默认值</dt><dd>{defaultValue}</dd></div>
                      <div><dt>单位</dt><dd>{item.unit}</dd></div>
                      <div><dt>取值范围</dt><dd>{range}</dd></div>
                      <div><dt>来源</dt><dd>{item.source ?? "待老师提供"}</dd></div>
                    </dl>
                  </div>
                );
              })}
              {group.id === "donation" && b2Mode && <p className="helper b2-donation-note">B2 工程预设固定按捐前劳动税基 5% 计算动态捐赠；固定金额已隐藏并清除，不发送 <code>amount</code>、<code>donation_yuan</code> 或 <code>donation_base_rate</code>。</p>}
              {group.id === "social" && b2Mode && <p className="helper">医保支持标准作为 B2 覆盖项在下方单独设置，单位为元/户/年。</p>}
            </details>
          ))}
        </div>
        {b2Mode && onMedicalStandard && medicalStandard !== undefined && baselineMedicalStandard !== undefined &&
          <section id="settings-b2-medical" className="parameter b2-medical-setting" aria-labelledby="b2-medical-title">
            <div className="parameter-heading">
              <div>
                <strong id="b2-medical-title">B2 医保支持标准</strong>
                <small>medical_standard · 元/户/年</small>
              </div>
              {medicalChanged && <span className="modified-dot" role="img" aria-label="已修改" />}
            </div>
            <SettingNumber key={"b2-medical-" + resetCount} disabled={classroom.scenario === "baseline"} id="pro-medical-standard" value={medicalStandard}
              label="B2 医保支持标准" unit="元/户/年" description="pro-medical-standard-basis"
              min={0} max={Number.MAX_SAFE_INTEGER} step={100}
              validate={value => Number.isFinite(value) && value >= 0
                ? null
                : "医保支持标准必须是非负有限数值。"}
              feedback={medicalChanged
                ? "只发送相对目录 baseline 修改后的 medical_standard。"
                : "与目录 baseline 一致，不发送 medical_standard。"}
              onChange={onMedicalStandard}
              onRestore={() => onMedicalStandard(baselineMedicalStandard)} />
            <dl id="pro-medical-standard-basis" className="parameter-basis">
              <div><dt>目录基准</dt><dd>{baselineMedicalStandard} 元/户/年</dd></div>
              <div><dt>取值范围</dt><dd>非负有限数值</dd></div>
            </dl>
          </section>}
        <details id="settings-transmission-chain" className="transmission-details">
          <summary><strong>传导链</strong><small>查看税率、税额、社保资金、储蓄和下一年度财产收入的后端汇总结果</small></summary>
          {!pending && <TransmissionChain worlds={worlds} year={year} groupIndex={selectedGroup} changedNodes={changedNodes} />}
        </details>
        <section id="settings-data-source" className="data-source-note" aria-labelledby="data-source-title">
          <div className="data-source-heading">
            <h3 id="data-source-title">数据来源</h3>
            <DataSourceBadge source={source} />
          </div>
          <p>{DATA_SOURCE_DESCRIPTIONS[source]}</p>
          {source === "demo" && <p>{DEMO_POPULATION_DESCRIPTION}</p>}
          {capabilities.totalAssetsVaries
            ? <p>当前数据中，政策干预情景与基准情景的家庭{wealthName}存在可检测差异，总量问题已开放。</p>
            : source === "demo"
              ? <p>当前演示数据中，政策只改变财富在各收入群体之间的分配比例，不改变家庭{wealthName}。{wealthName}随政策变化的问题，将在接入完整模型后开放。</p>
              : <p>当前数据中，政策只改变财富在各收入群体之间的分配比例，不改变家庭{wealthName}。{wealthName}随政策变化的问题，将在模型提供总量变化后开放。</p>}
        </section>
      </div>
    </dialog>
  );
}
