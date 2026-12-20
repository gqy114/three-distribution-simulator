import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { SimulationDataset } from "./dataCapabilities";
import { adaptBackendTimeline } from "./backendTimeline";
import { ComparisonApiError } from "./comparisonApi";
import type { ComparisonApiErrorKind } from "./comparisonApi";
import type { SimulationInput } from "./taxBrackets";

export type SimulationLoader = (input: SimulationInput, signal: AbortSignal) => Promise<unknown>;

export interface RequestFailure {
  kind: ComparisonApiErrorKind;
  message: string;
  status: number | null;
  code: string | null;
  field: string | null;
  details?: unknown;
}

export type BackendRequestPhase = "idle" | "loading" | "ready" | "error";

export interface BackendSimulationState {
  dataset: SimulationDataset | null;
  phase: BackendRequestPhase;
  /** 保留的图表来自上一次参数计算，不是当前参数的新结果。 */
  stale: boolean;
  failure: RequestFailure | null;
  retry: () => void;
}

interface Options {
  debounceMs?: number;
}

function simulationKey(input: SimulationInput) {
  return JSON.stringify({
    classroom: input.classroom,
    taxBrackets: input.taxBrackets,
    units: input.units,
  });
}

function policyYearOf(input: SimulationInput) {
  return input.classroom.scenario === "baseline" ? null : input.classroom.intervention;
}

function asFailure(error: unknown): RequestFailure {
  if (error instanceof ComparisonApiError) {
    const field = error.field ? "字段 " + error.field + "：" : "";
    return {
      kind: error.kind,
      message: field + error.message,
      status: error.status,
      code: error.code,
      field: error.field,
      details: error.details,
    };
  }
  if (error instanceof Error) {
    const validation = error.message.startsWith("仿真序列校验失败");
    return {
      kind: validation ? "invalid-response" : "unknown",
      message: error.message,
      status: null,
      code: null,
      field: null,
    };
  }
  return {
    kind: "unknown",
    message: String(error),
    status: null,
    code: null,
    field: null,
  };
}

/**
 * 把输入变化调度为真实后端请求。
 * - 约 300ms 防抖，拖动滑块不会逐帧请求。
 * - 新输入会取消旧请求并递增序号，迟到响应不能覆盖新结果。
 * - 重算期间保留上一次有效结果，但通过 stale 明确标记。
 */
export function useBackendSimulation(
  loader: SimulationLoader | undefined,
  input: SimulationInput,
  options: Options = {},
): BackendSimulationState {
  const debounceMs = options.debounceMs ?? 300;
  const currentKey = useMemo(() => simulationKey(input), [input]);
  const [loaded, setLoaded] = useState<{ dataset: SimulationDataset; key: string } | null>(null);
  const [phase, setPhase] = useState<BackendRequestPhase>("idle");
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const [retryToken, setRetryToken] = useState(0);
  const sequence = useRef(0);
  const retryImmediately = useRef<string | null>(null);

  const retry = useCallback(() => {
    retryImmediately.current = currentKey;
    setRetryToken(value => value + 1);
  }, [currentKey]);

  useEffect(() => {
    if (!loader) {
      setPhase("idle");
      setFailure(null);
      setLoaded(null);
      return;
    }
    const requestId = ++sequence.current;
    const immediate = retryImmediately.current === currentKey;
    if (immediate) retryImmediately.current = null;
    setPhase("loading");
    setFailure(null);
    let controller: AbortController | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const start = () => {
      controller = new AbortController();
      void loader(input, controller.signal)
        .then(payload => {
          if (requestId !== sequence.current || controller?.signal.aborted) return;
          const dataset = adaptBackendTimeline(payload, policyYearOf(input));
          setLoaded({ dataset, key: currentKey });
          setPhase("ready");
          setFailure(null);
        })
        .catch((error: unknown) => {
          if (requestId !== sequence.current || controller?.signal.aborted) return;
          setPhase("error");
          setFailure(asFailure(error));
        });
    };

    if (immediate || debounceMs <= 0) start();
    else timer = setTimeout(start, debounceMs);

    return () => {
      if (timer !== undefined) clearTimeout(timer);
      controller?.abort();
    };
  }, [currentKey, debounceMs, input, loader, retryToken]);

  const dataset = loaded?.dataset ?? null;
  return {
    dataset,
    phase,
    stale: dataset !== null && loaded?.key !== currentKey,
    failure,
    retry,
  };
}
