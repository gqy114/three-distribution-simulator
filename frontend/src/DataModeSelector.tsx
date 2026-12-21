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
  request?: string;
  mode: SimulationMode;
  catalog: PresetCatalogViewState;
  onLocal: () => void;
  onB2: () => void;
}

function yesNo(value: boolean) {
  return value ? "是" : "否";
}

export function DataModeSelector({ mode, catalog, onLocal, onB2, request }: Props) {
  const metadata = catalog.metadata ?? catalog.preset;
  const activeB2 = mode === "b2_preset";
  return (
    <section className="data-mode-panel" aria-label="数据模式">
      <div className="data-mode-options" role="group" aria-label="选择数据模式">
        <button type="button" data-data-mode="local_full" aria-pressed={!activeB2} onClick={onLocal}>基础演示样本</button>
        <button type="button" data-data-mode="b2_preset" aria-pressed={activeB2}
          aria-busy={catalog.status === "loading"} onClick={onB2}>课堂试用方案</button>
        <a className="button" href="?view=dynamic" target="_blank" rel="noopener">动态分层实验 ↗</a>
      </div>
      {activeB2 && metadata && <strong className="sample-count">
        {metadata.householdCount ?? "户数不可用"}{metadata.householdCount !== undefined && "户"} · {metadata.populationCount ?? "人口不可用"}{metadata.populationCount !== undefined && "人"}
      </strong>}
      <span>{activeB2 ? (metadata?.synthetic ? "模拟家庭数据" : "未标记为模拟样本") + " · 参数待教师确认" : "模拟家庭数据 · 基础样本"}</span>
      {catalog.status === "loading" && <span role="status">正在核对课堂方案…</span>}
      {metadata && <details className="catalog-details">
        <summary>试用方案详情</summary>
        <dl className="data-mode-meta" aria-label="B2 预设目录信息">
          <div><dt>目录名称</dt><dd>{metadata.displayName}</dd></div>
          <div><dt>状态</dt><dd>{metadata.status}</dd></div>
          <div><dt>教师确认</dt><dd>{yesNo(metadata.teacherConfirmed)}</dd></div>
          <div><dt>模拟数据</dt><dd>{yesNo(metadata.synthetic)}</dd></div>
          <div><dt>家庭样本数</dt><dd>{metadata.sampleCount.toLocaleString("zh-CN")}</dd></div>
          <div><dt>版本</dt><dd>{metadata.presetVersion}</dd></div>
          <div><dt>预设标识</dt><dd>{metadata.presetId}</dd></div>
          <div><dt>样本哈希</dt><dd>{metadata.sampleHash ?? "未提供"}</dd></div>
        </dl>
        <p>教学试用（test_only 联调），不代表现实统计。捐前劳动税基 5% 为试用意愿基准。缓存命中仅表示可复用基准计算。</p>
        {activeB2 && request && <code>{request}</code>}
      </details>}
      {catalog.status === "error" && <div className="data-mode-error" role="alert">
        <span>课堂方案读取失败，请更新方案或检查连接。</span>
        <button type="button" className="button" onClick={onB2}>重新读取课堂方案</button>
        <details><summary>错误详情</summary>{catalog.error}</details>
      </div>}
    </section>
  );
}
