import { postComparison } from "./comparisonApi";
import type { ComparisonPostOptions } from "./comparisonApi";
import { buildComparisonRequest } from "./comparisonRequest";
import type { SimulationLoader } from "./useBackendSimulation";

/** 正式入口唯一的数据加载器：先映射课堂输入，再 POST 到真实比较接口。 */
export function createProductionLoader(options: ComparisonPostOptions = {}): SimulationLoader {
  return (input, signal) => postComparison(buildComparisonRequest(input), signal, options);
}
