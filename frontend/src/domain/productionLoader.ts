import { B2PresetError, buildPresetComparisonRequest, readB2Preset, sameB2Baseline } from "./b2Preset";
import {
  getPresetCatalog,
  postComparison,
  postPresetComparison,
} from "./comparisonApi";
import type { ComparisonPostOptions, PresetCatalogLoader } from "./comparisonApi";
import { buildComparisonRequest } from "./comparisonRequest";
import { normalizeSimulationRun } from "./simulationRun";
import type { BackendSimulationLoader } from "./useBackendSimulation";

export interface ProductionApi {
  loadSimulation: BackendSimulationLoader;
  loadPresetCatalog: PresetCatalogLoader;
}

/** 共享同一 API 地址与传输配置；B2 每次计算都重新读取并校验工程预设目录。 */
export function createProductionApi(options: ComparisonPostOptions = {}): ProductionApi {
  const loadPresetCatalog: PresetCatalogLoader = signal => getPresetCatalog(signal, options);
  const loadSimulation: BackendSimulationLoader = async (source, signal) => {
    const run = normalizeSimulationRun(source);
    if (run.mode === "local_full") {
      return postComparison(buildComparisonRequest(run.input), signal, options);
    }
    const catalog = await loadPresetCatalog(signal);
    const latest = readB2Preset(catalog);
    if (run.preset.presetId !== latest.presetId
      || run.preset.presetVersion !== latest.presetVersion
      || !sameB2Baseline(run.preset.baseline, latest.baseline)) {
      throw new B2PresetError(
        "preset_changed",
        "预设目录已变化，请重新选择 B2 工程模式并确认目录基准。",
        latest,
      );
    }
    return postPresetComparison(
      buildPresetComparisonRequest(run.input, latest, run.medicalStandard),
      signal,
      options,
    );
  };
  return { loadSimulation, loadPresetCatalog };
}

/** 兼容旧调用方的完整请求加载器；生产入口应使用 createProductionApi。 */
export function createProductionLoader(options: ComparisonPostOptions = {}): BackendSimulationLoader {
  return createProductionApi(options).loadSimulation;
}
