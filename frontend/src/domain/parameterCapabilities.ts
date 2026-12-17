export type ParameterCapabilitySource = "backend" | "frontend-fallback";

export interface ParameterCapabilities {
  source: ParameterCapabilitySource;
  supportedParameters: readonly string[];
}

// 后端能力声明接入前，仅当前演示曲线实际读取的课堂参数标为已接入。
export const FRONTEND_FALLBACK_PARAMETER_CAPABILITIES: ParameterCapabilities = {
  source: "frontend-fallback",
  supportedParameters: ["scenario", "strength", "amount", "intervention"],
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

// 后端返回 capabilities.supportedParameters 后立即覆盖前端临时配置。
export function readParameterCapabilities(payload: unknown): ParameterCapabilities {
  if (!isRecord(payload) || !("capabilities" in payload)) {
    return FRONTEND_FALLBACK_PARAMETER_CAPABILITIES;
  }
  const capabilities = payload.capabilities;
  if (!isRecord(capabilities) || !Array.isArray(capabilities.supportedParameters)) {
    throw new Error("参数能力声明应包含 capabilities.supportedParameters 数组");
  }
  const supported = capabilities.supportedParameters;
  if (!supported.every((key): key is string => typeof key === "string" && key.length > 0)) {
    throw new Error("capabilities.supportedParameters 只能包含非空字符串");
  }
  return {
    source: "backend",
    supportedParameters: Array.from(new Set(supported)),
  };
}

export function isParameterWired(key: string, capabilities: ParameterCapabilities) {
  return capabilities.supportedParameters.includes(key);
}
