import type {
  B2Preset,
  B2PresetMetadata,
} from "./domain/b2Preset";
import type { SimulationMode } from "./domain/simulationRun";

export interface PresetCatalogViewState {
  status: "idle" | "loading" | "ready" | "error";
  preset: B2Preset | null;
  metadata: B2PresetMetadata | null;
  error: string | null;
}

interface Props {
  mode: SimulationMode;
  catalog: PresetCatalogViewState;
  onLocal: () => void;
  onB2: () => void;
}

function yesNo(value: boolean) {
  return value ? "是" : "否";
}

export function DataModeSelector({ mode, catalog, onLocal, onB2 }: Props) {
  const metadata = catalog.metadata ?? catalog.preset;
  const activeB2 = mode === "b2_preset";
  return (
    <section className="data-mode-panel" aria-label="数据模式">
      <div className="data-mode-heading">
        <strong>数据模式</strong>
        <small>本地教学样本与 B2 工程预设分别请求，不会混用。</small>
      </div>
      <div className="data-mode-options" role="group" aria-label="选择数据模式">
        <button type="button" data-data-mode="local_full" aria-pressed={!activeB2} onClick={onLocal}>
          <strong>本地教学样本</strong>
          <small>完整请求 · 保留原联调模式</small>
        </button>
        <button type="button" data-data-mode="b2_preset" aria-pressed={activeB2}
          aria-busy={catalog.status === "loading"} onClick={onB2}>
          <strong>B2 工程预设</strong>
          <small>候选 · 未经教师确认</small>
        </button>
      </div>
      {!activeB2 && <p className="data-mode-note">本地 3000 户教学样本不是 B2 候选预设，也不是服务端工程样本。</p>}
      {catalog.status === "loading" &&
        <p className="data-mode-feedback" role="status">
          正在读取 <code>/api/presets</code> 并校验 B2 候选版本…
        </p>}
      {metadata && <dl className="data-mode-meta" aria-label="B2 预设目录信息">
        <div><dt>目录名称</dt><dd>{metadata.displayName}</dd></div>
        <div><dt>status</dt><dd>{metadata.status}</dd></div>
        <div><dt>teacher_confirmed</dt><dd>{metadata.teacherConfirmed ? "是" : "否"}</dd></div>
        <div><dt>synthetic</dt><dd>{yesNo(metadata.synthetic)}</dd></div>
        <div><dt>样本数</dt><dd>{metadata.sampleCount.toLocaleString("zh-CN")}</dd></div>
        <div><dt>版本</dt><dd>{metadata.presetVersion}</dd></div>
      </dl>}
      {activeB2 && catalog.preset &&
        <p className="data-mode-note">
          当前按目录 baseline 计算：未修改时发送 <code>policy: {"{}"}</code>，只发送实际修改项。动态捐赠固定按捐前劳动税基 5%，不发送固定金额或捐赠比率覆盖。
        </p>}
      {metadata?.synthetic &&
        <p className="data-mode-warning">该工程/合成样本仅用于 test_only 联调，不代表教师确认参数或现实家庭分布。</p>}
      {catalog.status === "error" && catalog.error &&
        <div className="data-mode-error" role="alert">
          <span>{catalog.error}</span>
          <button type="button" className="button" onClick={onB2}>重新读取工程预设</button>
        </div>}
    </section>
  );
}
