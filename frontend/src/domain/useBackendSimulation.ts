import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { SimulationDataset } from "./dataCapabilities";
import { adaptBackendTimeline } from "./backendTimeline";
import { ComparisonApiError } from "./comparisonApi";
import type { ComparisonApiErrorKind } from "./comparisonApi";
import { B2PresetError } from "./b2Preset";
import type { SimulationInput } from "./taxBrackets";
import { normalizeSimulationRun } from "./simulationRun";
import type { SimulationMode, SimulationRun } from "./simulationRun";

export type SimulationSource = SimulationRun | SimulationInput;
export type SimulationLoader = (input: SimulationInput, signal: AbortSignal) => Promise<unknown>;
export type BackendSimulationLoader = (source: SimulationSource, signal: AbortSignal) => Promise<unknown>;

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
  waitingForPrevious: boolean;
  /** 保留的图表来自上一次参数计算，不是当前参数的新结果。 */
  stale: boolean;
  sameMode: boolean;
  failure: RequestFailure | null;
  retry: () => void;
}

interface Options {
  debounceMs?: number;
}

interface ActiveRequest {
  id: number;
  key: string;
  mode: SimulationMode;
  controller: AbortController;
  afterSettle: (() => void) | null;
}

function simulationKey(source: SimulationSource) {
  const run = normalizeSimulationRun(source);
  if (run.mode === "local_full") {
    return JSON.stringify({
      mode: run.mode,
      classroom: run.input.classroom,
      taxBrackets: run.input.taxBrackets,
      units: run.input.units,
    });
  }
  return JSON.stringify({
    mode: run.mode,
    presetId: run.preset.presetId,
    presetVersion: run.preset.presetVersion,
    presetBaseline: run.preset.baseline,
    medicalStandard: run.medicalStandard,
    classroom: run.input.classroom,
    taxBrackets: run.input.taxBrackets,
    units: run.input.units,
  });
}

function policyYearOf(source: SimulationSource) {
  const classroom = normalizeSimulationRun(source).input.classroom;
  return classroom.scenario === "baseline" ? null : classroom.intervention;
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
  if (error instanceof B2PresetError) {
    return {
      kind: "invalid-response",
      message: error.message,
      status: null,
      code: error.code,
      field: null,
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
  loader: SimulationLoader | BackendSimulationLoader | undefined,
  source: SimulationSource,
  options: Options = {},
): BackendSimulationState {
  const debounceMs = options.debounceMs ?? 300;
  const currentKey = useMemo(() => simulationKey(source), [source]);
  const [loaded, setLoaded] = useState<{ dataset: SimulationDataset; key: string; mode: SimulationRun["mode"] } | null>(null);
  const [phase, setPhase] = useState<BackendRequestPhase>("idle");
  const [waitingForPrevious, setWaitingForPrevious] = useState(false);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const [retryToken, setRetryToken] = useState(0);
  const sequence = useRef(0);
  const retryImmediately = useRef<string | null>(null);
  const activeRequest = useRef<ActiveRequest | null>(null);

  const retry = useCallback(() => {
    retryImmediately.current = currentKey;
    setRetryToken(value => value + 1);
  }, [currentKey]);

  useEffect(() => () => {
    sequence.current += 1;
    const active = activeRequest.current;
    activeRequest.current = null;
    if (active) {
      active.afterSettle = null;
      active.controller.abort();
    }
  }, []);

  useEffect(() => {
    const requestId = ++sequence.current;
    if (!loader) {
      const active = activeRequest.current;
      activeRequest.current = null;
      if (active) {
        active.afterSettle = null;
        active.controller.abort();
      }
      setPhase("idle");
      setWaitingForPrevious(false);
      setFailure(null);
      setLoaded(null);
      return;
    }
    const immediate = retryImmediately.current === currentKey;
    if (immediate) retryImmediately.current = null;
    setPhase("loading");
    setWaitingForPrevious(false);
    setFailure(null);
    const normalized = normalizeSimulationRun(source);
    const requestMode = normalized.mode;
    const loaderSource = normalized.mode === "local_full" ? normalized.input : normalized;
    const existing = activeRequest.current;

    if (existing?.key === currentKey && existing.mode === requestMode) {
      existing.id = requestId;
      existing.afterSettle = null;
      return;
    }

    if (existing && existing.mode === requestMode) {
      existing.afterSettle = null;
      existing.controller.abort();
      activeRequest.current = null;
    }

    let controller: AbortController | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const launch = () => {
      if (requestId !== sequence.current) return;
      controller = new AbortController();
      const entry: ActiveRequest = {
        id: requestId,
        key: currentKey,
        mode: requestMode,
        controller,
        afterSettle: null,
      };
      activeRequest.current = entry;
      setWaitingForPrevious(false);
      void (loader as BackendSimulationLoader)(loaderSource, controller.signal)
        .then(payload => {
          if (activeRequest.current !== entry
            || entry.id !== sequence.current
            || controller?.signal.aborted) return;
          const dataset = adaptBackendTimeline(payload, policyYearOf(source));
          const series = dataset.frames;
          if (series && [...series.baseline, ...series.intervention].some(f => f.wealthBasis !== series.baseline[0].wealthBasis)) {
            throw new Error("两种情景及各年财富口径必须一致");
          }
          setLoaded({ dataset, key: entry.key, mode: entry.mode });
          setPhase("ready");
          setFailure(null);
        })
        .catch((error: unknown) => {
          if (activeRequest.current !== entry
            || entry.id !== sequence.current
            || controller?.signal.aborted) return;
          setPhase("error");
          setFailure(asFailure(error));
        })
        .finally(() => {
          if (activeRequest.current !== entry) return;
          activeRequest.current = null;
          const next = entry.afterSettle;
          entry.afterSettle = null;
          next?.();
        });
    };

    if (existing && existing.mode !== requestMode) {
      setWaitingForPrevious(true);
      existing.afterSettle = launch;
      return;
    }

    if (immediate || debounceMs <= 0) launch();
    else timer = setTimeout(launch, debounceMs);

    return () => {
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [currentKey, debounceMs, source, loader, retryToken]);

  const dataset = loaded?.dataset ?? null;
  return {
    dataset,
    phase,
    waitingForPrevious,
    sameMode: loaded?.mode === normalizeSimulationRun(source).mode,
    stale: dataset !== null && loaded?.key !== currentKey,
    failure,
    retry,
  };
}
