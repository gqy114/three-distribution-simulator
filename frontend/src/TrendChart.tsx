import { useChartSize } from "./ChartSize";
import { amountWan, totalWan, wealthLabel, populationPercent } from "./domain/wealth";
import { firstAffectedYear, isAffected, observationYear, policyTimingHint, snapshotProgress } from "./domain/timeline";
import { DATA_CAPABILITY_CONFIG, quantizeDifference } from "./domain/dataCapabilities";
import { differenceText } from "./domain/differenceDisplay";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { MouseEvent as ReactMouseEvent, PointerEvent } from "react";
import type { LineSeriesOption } from "echarts/charts";
import type { GridComponentOption } from "echarts/components";
import type { ComposeOption } from "echarts/core";
import { init } from "./echarts";
import {
  GROUPS,
  LAST_YEAR,
  formatShare,
  hasVisualizableWealthShares,
  money,
  wealthShareUnavailableReason,
} from "./data";
import type { ChartMode, CompareView, Theme, WorldFrames, YearFrame } from "./data";
import { groupColor, groupStyle, palette } from "./visuals";
import type { GroupInteraction } from "./visuals";

type Options = ComposeOption<LineSeriesOption | GridComponentOption>;
const BASE_GRID = { left: 72, right: 26, top: 42, bottom: 32 };

interface TrendPlotSurfaceProps {
  options: Options;
  intro: boolean;
  ariaLabel: string;
  onClick: (event: ReactMouseEvent<HTMLDivElement>) => void;
  onPointerMove: (event: PointerEvent<HTMLDivElement>) => void;
  onPointerLeave: () => void;
}

// 每个绘图容器独立管理 ECharts 实例，尺寸观察和销毁都跟随组件真实生命周期。
function TrendPlotSurface({ options, intro, ariaLabel, onClick, onPointerMove, onPointerLeave }: TrendPlotSurfaceProps) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<ReturnType<typeof init> | null>(null);

  useLayoutEffect(() => {
    const element = host.current;
    if (!element) return;
    const instance = init(element, undefined, { renderer: "canvas" });
    chart.current = instance;
    let frame = 0;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        if (!element.isConnected) return;
        const { clientWidth, clientHeight } = element;
        if (clientWidth && clientHeight && (clientWidth !== instance.getWidth() || clientHeight !== instance.getHeight())) {
          instance.resize({ width: clientWidth, height: clientHeight });
        }
      });
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      instance.dispose();
      if (chart.current === instance) chart.current = null;
    };
  }, []);

  useLayoutEffect(() => {
    const instance = chart.current;
    const element = host.current;
    if (!instance || !element) return;
    if (element.clientWidth && element.clientHeight && (element.clientWidth !== instance.getWidth() || element.clientHeight !== instance.getHeight())) {
      instance.resize({ width: element.clientWidth, height: element.clientHeight });
    }
    instance.setOption(options, { replaceMerge: ["series"] });
  }, [options]);

  return <div ref={host} className="trend-canvas" data-intro={intro || undefined} role="img" aria-label={ariaLabel}
    onClick={onClick} onPointerMove={onPointerMove} onPointerLeave={onPointerLeave} onPointerCancel={onPointerLeave} />;
}

function differenceStep(moneyMode: boolean) {
  return moneyMode ? DATA_CAPABILITY_CONFIG.totalAssetsDisplayStep : DATA_CAPABILITY_CONFIG.shareDisplayStep;
}

function deltaLabel(delta: number | null, moneyMode: boolean, arrows = false) {
  if (delta === null) return "不可用";
  const difference = quantizeDifference(delta, 0, differenceStep(moneyMode));
  return differenceText(difference, moneyMode ? "万元" : "百分点", arrows ? "arrows" : "signed");
}

function differenceDirection(delta: number | null, moneyMode: boolean) {
  if (delta === null) return 0;
  return quantizeDifference(delta, 0, differenceStep(moneyMode)).direction;
}

interface TrendProps {
  worlds: WorldFrames;
  layout: CompareView;
  year: number;
  position: number;
  mode: ChartMode;
  theme: Theme;
  animateIntro: boolean;
  reducedMotion: boolean;
  fontScale: number;
  intervention: number | null;
  policyPath: string | null;
  pulse: boolean;
  playing: boolean;
  interaction: GroupInteraction;
  onMode: (mode: ChartMode) => void;
  onYear: (year: number) => void;
}

export function TrendChart({ worlds, layout, year, position, mode, theme, animateIntro, reducedMotion, fontScale, intervention, policyPath, pulse, playing, interaction, onMode, onYear }: TrendProps) {
  const chartSize = useChartSize("财富趋势");
  const { active, pinned, onHover, onPin } = interaction;
  const frames = worlds.intervention;
  const baselineFrames = worlds.baseline;
  const moneyMode = mode === "amount";
  const colors = palette[theme];
  // 差值视图按选中群体展示，默认低收入组。
  const focus = active ?? 0;
  const grid = {
    left: Math.round(BASE_GRID.left * fontScale), right: Math.round(BASE_GRID.right * fontScale),
    top: Math.round(BASE_GRID.top * fontScale), bottom: Math.round(BASE_GRID.bottom * fontScale),
  };
  const plotInset = `${grid.top}px ${grid.right}px ${grid.bottom}px ${grid.left}px`;
  const [point, setPoint] = useState<{ x: number; y: number; year: number } | null>(null);
  const card = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (!point || !card.current) return;
    const place = () => {
      if (!card.current) return;
      const { width, height } = card.current.getBoundingClientRect();
      const clamp = (value: number, limit: number) => Math.max(8, Math.min(value, limit - 8));
      const roomRight = window.innerWidth - point.x >= width + 22;
      const roomLeft = point.x >= width + 22;
      const left = roomRight ? point.x + 14 : roomLeft ? point.x - width - 14 : point.x - width / 2;
      const top = roomRight || roomLeft ? point.y - height / 2
        : point.y >= height + 22 ? point.y - height - 14 : point.y + 14;
      card.current.style.left = clamp(left, window.innerWidth - width) + "px";
      card.current.style.top = clamp(top, window.innerHeight - height) + "px";
    };
    place();
    let frame = 0;
    const schedulePlace = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(place);
    };
    const observer = new ResizeObserver(schedulePlace);
    observer.observe(card.current);
    window.addEventListener("resize", schedulePlace);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", schedulePlace);
    };
  }, [point]);

  const dismissHover = useCallback(() => {
    setPoint(null);
    onHover(null);
  }, [onHover]);

  // 播放、年份和比较方式变化后，旧的悬停年份立即失效，避免与时间轴错位。
  useEffect(() => {
    dismissHover();
  }, [dismissHover, intervention, layout, mode, playing, worlds, year]);

  useEffect(() => {
    if (!point) return;
    const clearWhenOutside = () => dismissHover();
    window.addEventListener("blur", clearWhenOutside);
    document.documentElement.addEventListener("pointerleave", clearWhenOutside);
    return () => {
      window.removeEventListener("blur", clearWhenOutside);
      document.documentElement.removeEventListener("pointerleave", clearWhenOutside);
    };
  }, [dismissHover, point]);

  const groupMeasure = useCallback((frame: YearFrame, index: number) =>
    moneyMode
      ? amountWan(frame.groups[index], frame) / 10000
      : hasVisualizableWealthShares(frame) && typeof frame.groups[index].wealthShare === "number" ? frame.groups[index].wealthShare * 100 : null, [moneyMode]);
  const effectMeasure = useCallback((index: number, group: number) =>
    moneyMode
      ? amountWan(frames[index].groups[group], frames[index]) - amountWan(baselineFrames[index].groups[group], baselineFrames[index])
      : typeof frames[index].groups[group].wealthShare === "number"
        && typeof baselineFrames[index].groups[group].wealthShare === "number"
        ? (frames[index].groups[group].wealthShare - baselineFrames[index].groups[group].wealthShare) * 100
        : null, [baselineFrames, frames, moneyMode]);

  // 并列与叠加共用同一量程：两种情景取同一最大值，保证左右可比。
  const negative = moneyMode && layout !== "effect" && [frames, baselineFrames].some(series => series.some(f => f.groups.some(g => amountWan(g, f) < 0)));
  const stackMax = useMemo(() => {
    if (!moneyMode) return 100;
    const peak = Math.max(...frames.map(frame => totalWan(frame)), ...baselineFrames.map(frame => totalWan(frame)));
    return Math.max(4, Math.ceil(peak / 40000) * 4);
  }, [baselineFrames, frames, moneyMode]);
  const effectRange = useMemo(() => {
    const values = frames
      .map((_, index) => effectMeasure(index, focus))
      .filter((value): value is number => typeof value === "number");
    const bound = Math.max(moneyMode ? 100 : .2, ...values.map(Math.abs)) * 1.15;
    const step = moneyMode ? Math.pow(10, Math.floor(Math.log10(bound))) / 2 : .5;
    return Math.ceil(bound / step) * step;
  }, [effectMeasure, focus, frames, moneyMode]);
  const markerValue = useCallback((frame: YearFrame) => moneyMode ? totalWan(frame) / 10000 : 100, [moneyMode]);

  const stackSeries = useCallback((world: YearFrame[], key: string, ghost: boolean): LineSeriesOption[] => {
    const series: LineSeriesOption[] = GROUPS.map((group, index) => {
      const color = groupColor(index, theme);
      const dim = active !== null && index !== active;
      const overlayFade = layout === "overlay" && index !== focus;
      return {
        id: key + group.code, name: group.label, type: "line", stack: key, zlevel: 1,
        showSymbol: false, itemStyle: { color },
        lineStyle: {
          color, width: active === index ? 2.8 : index < 2 ? 1.9 : 1.3,
          type: ghost ? "dashed" as const : "solid" as const,
          opacity: overlayFade ? .2 : dim ? .56 : ghost ? .85 : 1,
        },
        areaStyle: ghost ? { color, opacity: overlayFade ? .04 : .1 } : {
          color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color }, { offset: 1, color: color + (index < 2 ? "bd" : "77") }] },
          opacity: overlayFade ? .12 : dim ? .24 : active === index || index < 2 ? .92 : .59,
        },
        emphasis: { disabled: true },
        data: world.map(frame => [frame.year, groupMeasure(frame, index)]),
      };
    });
    series.push({
      id: key + "total", name: "总量 · 五组合计", type: "line", showSymbol: false, zlevel: 1, z: 8,
      data: world.map(frame => [frame.year, moneyMode || hasVisualizableWealthShares(frame) ? markerValue(frame) : null]),
      lineStyle: {
        color: ghost ? colors.ghost : colors.line, width: 2, type: ghost ? "dashed" as const : "solid" as const,
        opacity: moneyMode ? 1 : 0, shadowBlur: theme === "console" && !ghost ? 8 : 0, shadowColor: colors.line,
      },
      markPoint: {
        symbol: "circle", symbolSize: 8, silent: true, label: { show: false },
        data: intervention === null || ghost ? [] : [{
          name: "年末调整", coord: [intervention, markerValue(world[intervention])] as [number, number],
          symbolSize: 12, itemStyle: { color: colors.marker, borderColor: colors.background, borderWidth: 2, shadowBlur: 14, shadowColor: colors.marker },
        }],
      },
      markLine: {
        symbol: "none", silent: true, animation: false,
        data: intervention === null ? [] : [{ xAxis: intervention, lineStyle: { color: colors.marker, type: "dashed" as const, width: 1.5 }, label: { show: false } }],
      },
    });
    return series;
  }, [active, colors, focus, groupMeasure, intervention, layout, markerValue, moneyMode, theme]);

  // 叠加视图：基准情景画成虚线轮廓，选中群体两条线之间填充政策效果。
  const overlaySeries = useMemo((): LineSeriesOption[] => {
    const series = stackSeries(baselineFrames, "baseline", true);
    const gap = frames.map((frame, index) => {
      const current = groupMeasure(frame, focus);
      const reference = groupMeasure(baselineFrames[index], focus);
      return [
        frame.year,
        typeof current === "number" && typeof reference === "number" ? current - reference : null,
      ] as [number, number | null];
    });
    const positive = gap.map(([x, value]) => [x, value === null ? null : Math.max(0, value)] as [number, number | null]);
    const negative = gap.map(([x, value]) => [x, value === null ? null : Math.min(0, value)] as [number, number | null]);
    const base = baselineFrames.map(frame => [frame.year, groupMeasure(frame, focus)] as [number, number | null]);
    const band = (id: string, data: Array<[number, number | null]>, color: string): LineSeriesOption[] => [
      { id: id + "base", type: "line", stack: id, showSymbol: false, silent: true, zlevel: 1, z: 3, lineStyle: { opacity: 0 }, data: base, emphasis: { disabled: true } },
      { id: id + "fill", type: "line", stack: id, showSymbol: false, silent: true, zlevel: 1, z: 3, lineStyle: { opacity: 0 }, areaStyle: { color, opacity: .3 }, data, emphasis: { disabled: true } },
    ];
    series.push(...band("gapPos", positive, colors.positive), ...band("gapNeg", negative, colors.negative));
    return series;
  }, [baselineFrames, colors, focus, frames, groupMeasure, stackSeries]);

  // 叠加视图末端标注：所选群体在第 50 年的政策效果。
  const overlayEndDelta = effectMeasure(LAST_YEAR, focus);
  const overlayEndMeasure = groupMeasure(frames[LAST_YEAR], focus);
  const overlayEndLevel = overlayEndMeasure === null ? null : overlayEndMeasure / stackMax;

  const effectSeries = useMemo((): LineSeriesOption[] => {
    const data = frames.map((_, index) => [index, effectMeasure(index, focus)]);
    const color = groupColor(focus, theme);
    return [
      {
        id: "effect", name: GROUPS[focus].label + " · 政策效果", type: "line", showSymbol: false, zlevel: 1,
        lineStyle: { color, width: 2.6, shadowBlur: theme === "console" ? 6 : 0, shadowColor: color },
        areaStyle: { color, opacity: .16 },
        itemStyle: { color },
        data,
        markLine: {
          symbol: "none", silent: true, animation: false,
          data: [
            { yAxis: 0, lineStyle: { color: colors.line, type: "solid" as const, width: 3 }, label: { show: false } },
            ...(intervention === null ? [] : [{ xAxis: intervention, lineStyle: { color: colors.marker, type: "dashed" as const, width: 1.5 }, label: { show: false } }]),
          ],
        },
      },
    ];
  }, [colors, effectMeasure, focus, frames, intervention, theme]);

  const axisOptions = useCallback((min: number, max: number, percentAxis: boolean) => ({
    xAxis: {
      type: "value" as const, min: 0, max: LAST_YEAR, interval: 10,
      axisTick: { show: true, lineStyle: { color: colors.grid } }, axisLine: { lineStyle: { color: colors.grid } },
      axisLabel: { color: colors.text, fontSize: Math.round(16 * fontScale) },
      splitLine: { show: true, lineStyle: { color: colors.grid, opacity: .3 } },
    },
    yAxis: {
      type: "value" as const, min, max, splitNumber: 4,
      axisLabel: { color: colors.text, fontSize: Math.round(16 * fontScale), formatter: percentAxis ? "{value}%" : "{value}" },
      axisLine: { show: false }, splitLine: { lineStyle: { color: colors.grid } },
    },
  }), [colors, fontScale]);

  const sideOptions = useCallback((world: YearFrame[], key: string, ghost: boolean): Options => ({
    animation: false,
    textStyle: { fontFamily: "IBM Plex Mono, Microsoft YaHei, PingFang SC, monospace" },
    grid,
    ...axisOptions(0, stackMax, !moneyMode),
    series: stackSeries(world, key, ghost),
  }), [axisOptions, grid, moneyMode, stackMax, stackSeries]);

  const overlayOptions: Options = useMemo(() => ({
    animation: false,
    textStyle: { fontFamily: "IBM Plex Mono, Microsoft YaHei, PingFang SC, monospace" },
    grid,
    ...axisOptions(0, stackMax, !moneyMode),
    series: [...stackSeries(frames, "intervention", false), ...overlaySeries],
  }), [axisOptions, frames, grid, moneyMode, overlaySeries, stackMax, stackSeries]);

  const effectOptions: Options = useMemo(() => ({
    animation: false,
    textStyle: { fontFamily: "IBM Plex Mono, Microsoft YaHei, PingFang SC, monospace" },
    grid,
    ...axisOptions(-effectRange, effectRange, false),
    series: effectSeries,
  }), [axisOptions, effectRange, effectSeries, grid, moneyMode]);

  function locate(event: PointerEvent<HTMLDivElement> | ReactMouseEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const x = (event.clientX - box.left - grid.left) / (box.width - grid.left - grid.right);
    const y = (event.clientY - box.top - grid.top) / (box.height - grid.top - grid.bottom);
    if (x < 0 || x > 1 || y < 0 || y > 1) return null;
    const index = Math.round(x * LAST_YEAR);
    if (layout === "effect") return { index, group: -1 };
    let ceiling = 0;
    const value = (1 - y) * stackMax;
    const group = GROUPS.findIndex((_, row) => {
      const measure = groupMeasure(frames[index], row);
      if (measure === null) return false;
      ceiling += measure;
      return value <= ceiling;
    });
    return { index, group };
  }

  const hoverFrame = point ? frames[point.year] : null;
  const hoverBaseline = point ? baselineFrames[point.year] : null;
  const currentLow = frames[year].groups[0];
  const baselineLow = baselineFrames[year].groups[0];
  const lowDelta = moneyMode
    ? amountWan(currentLow, frames[year]) - amountWan(baselineLow, baselineFrames[year])
    : typeof currentLow.wealthShare === "number" && typeof baselineLow.wealthShare === "number"
      ? (currentLow.wealthShare - baselineLow.wealthShare) * 100
      : null;
  const lowReadout = (group: typeof currentLow, frame: YearFrame) => moneyMode
    ? money.format(amountWan(group, frame)) + " 万元"
    : formatShare(group.wealthShare);
  const eventYear = intervention === null ? 0 : observationYear(intervention, 1);
  const eventMeasure = effectMeasure(eventYear, focus);
  const eventLevel = intervention === null ? 0
    : layout === "effect" ? (eventMeasure === null ? 0 : (eventMeasure + effectRange) / (2 * effectRange))
      : markerValue(frames[eventYear]) / stackMax;
  const currentRaw = layout === "effect" ? effectMeasure(year, focus) : markerValue(frames[year]);
  const nextRaw = layout === "effect" ? effectMeasure(Math.min(year + 1, LAST_YEAR), focus) : markerValue(frames[Math.min(year + 1, LAST_YEAR)]);
  const currentValue = currentRaw ?? 0;
  const nextValue = nextRaw ?? currentValue;
  const playheadLevel = layout === "effect"
    ? (currentValue + (nextValue - currentValue) * snapshotProgress(position, intervention) + effectRange) / (2 * effectRange)
    : (currentValue + (nextValue - currentValue) * snapshotProgress(position, intervention)) / stackMax;
  const focusDelta = layout === "effect" ? effectMeasure(year, focus) : null;
  const shareUnavailable = !moneyMode
    && (!hasVisualizableWealthShares(frames[year]) || !hasVisualizableWealthShares(baselineFrames[year]));
  const shareUnavailableReason = !moneyMode
    ? wealthShareUnavailableReason(frames[year])
      ?? wealthShareUnavailableReason(baselineFrames[year])
      ?? frames[year].groups.find(group => group.wealthShare === null)?.wealthShareReason
      ?? baselineFrames[year].groups.find(group => group.wealthShare === null)?.wealthShareReason
      ?? "该年份净财富结构不适合展示占比"
    : null;

  const plotSurface = (key: string, world: "intervention" | "baseline" | "single") => (
    <div className="plot">
      {intervention !== null && world !== "baseline" && layout !== "effect" && <div className="policy-periods" aria-hidden="true" style={{ inset: plotInset }}>
        <div className="policy-before" style={{ width: eventYear / LAST_YEAR * 100 + "%" }} />
      </div>}
      <TrendPlotSurface
        options={key === "intervention" && layout === "side"
          ? sideOptions(frames, "intervention", false)
          : key === "baseline" && layout === "side"
            ? sideOptions(baselineFrames, "baseline", true)
            : layout === "overlay" ? overlayOptions : effectOptions}
        intro={animateIntro && !reducedMotion}
        ariaLabel={world === "baseline" ? "基准情景的五组" + wealthLabel(frames[year]) + (moneyMode ? "金额" : "占比") + "趋势，虚线表示。" : layout === "effect" ? "政策效果趋势：政策干预情景减基准情景，零线之上表示政策后更多。" : "政策干预情景的五组" + wealthLabel(frames[year]) + (moneyMode ? "金额" : "占比") + "趋势。点击图层或图例高亮收入组。"}
        onClick={event => {
          const hit = locate(event);
          if (!hit) return;
          if (hit.group >= 0 && layout !== "effect") onPin(hit.group);
          else onYear(hit.index);
        }}
        onPointerMove={event => {
          if (playing) return;
          const hit = locate(event);
          setPoint(hit ? { x: event.clientX, y: event.clientY, year: hit.index } : null);
          onHover(hit && hit.group >= 0 && layout !== "effect" ? hit.group : null);
        }}
        onPointerLeave={dismissHover}
      />
      {intervention !== null && <div className="policy-axis-label" style={{ insetInline: `${grid.left}px ${grid.right}px`, top: `${grid.top + 14}px` }}>
        <span style={{ left: `clamp(3.6rem, ${intervention / LAST_YEAR * 100}%, calc(100% - 3.6rem))` }} title={policyTimingHint(intervention)}>政策 · 第 {intervention} 年末调整</span>
      </div>}
      <span className="trend-axis-unit" style={{ right: grid.right + 6 + "px" }}>
        纵轴：{layout === "effect" ? (moneyMode ? "万元" : "百分点") : moneyMode ? "亿元" : "占比 %"}
      </span>
      {intervention !== null && pulse && !reducedMotion && world !== "baseline" && <span key={intervention + key} className="policy-pulse" aria-hidden="true" style={{
        left: `calc(${grid.left}px + (100% - ${grid.left + grid.right}px) * ${firstAffectedYear(intervention) / LAST_YEAR})`,
        top: `calc(${grid.top}px + (100% - ${grid.top + grid.bottom}px) * ${1 - eventLevel})`,
      }} />}
      <div className="trend-playhead" aria-hidden="true" style={{ inset: plotInset }}>
        <span style={{ left: position / LAST_YEAR * 100 + "%" }}>
          <i style={{ top: (1 - playheadLevel) * 100 + "%" }} />
        </span>
      </div>
      {layout === "overlay" && world === "single" && overlayEndDelta !== null && overlayEndLevel !== null && (
        <span className="trend-end-note" data-direction={differenceDirection(overlayEndDelta, moneyMode)} style={{
          right: grid.right + 4 + "px",
          top: `calc(${grid.top}px + (100% - ${grid.top + grid.bottom}px) * ${1 - overlayEndLevel})`,
        }}>政策效果 {deltaLabel(overlayEndDelta, moneyMode)}</span>
      )}
    </div>
  );

  return (
    <article data-size={chartSize.size} className="module trend-panel" data-layout={layout} onPointerLeave={dismissHover} onPointerCancel={dismissHover}>
      <div className="panel-heading">
        {chartSize.buttons}
        <div><h2>{layout === "effect" ? "政策效果 · " + GROUPS[focus].label : wealthLabel(frames[year]) + "长期演化"}</h2>
          {policyPath && intervention !== null && layout !== "effect" && <p className="policy-path"><b>{!isAffected(year, intervention) ? "第 " + intervention + " 年末调整" : "政策路径"}</b> {policyPath}</p>}
          {layout === "effect" && <p className="policy-path effect-hint">线在零线之上 = 干预后更多，之下 = 更少</p>}
        </div>
        <dl className="trend-reading" aria-label="本年关键读数">
          <div><dt>家庭{wealthLabel(frames[year])}</dt><dd>{(totalWan(frames[year]) / 10000).toFixed(2)} <small>亿元</small></dd></div>
          <div><dt>低收入组财富占比</dt><dd>{formatShare(currentLow.wealthShare)}</dd></div>
          <div><dt>中等收入组人口占比</dt><dd>{populationPercent(frames[year].groups[2])}</dd></div>
        </dl>
        <div className="segmented" role="group" aria-label="趋势图单位">
          <button type="button" data-mode="amount" aria-pressed={moneyMode} onClick={() => onMode("amount")}>金额</button>
          <button type="button" data-mode="share" aria-pressed={!moneyMode} onClick={() => onMode("share")}>占比</button>
        </div>
      </div>
      {shareUnavailable && <p className="chart-unavailable" role="status">
        第 {year} 年当前财富占比不可用：{shareUnavailableReason}。金额、人口、税收、资金流与时间轴仍可使用；切换到“金额”或占比恢复有效的年份即可继续查看。
      </p>}
      {shareUnavailable ? null : negative ? <p role="status" className="chart-unavailable">序列含负财富，无法用堆叠面积表示。请查看下方分组金额或切换差值图。</p> : layout === "side" ? (
        <div className="trend-pair">
          <section className="trend-world" data-world="intervention" aria-label="政策干预情景">
            <h3 className="world-tag"><i aria-hidden="true" />政策干预情景</h3>
            {plotSurface("intervention", "intervention")}
          </section>
          <section className="trend-world" data-world="baseline" aria-label="基准情景">
            <h3 className="world-tag"><i aria-hidden="true" />基准情景</h3>
            {plotSurface("baseline", "baseline")}
          </section>
        </div>
      ) : (
        <div className="trend-single">
          {layout === "overlay" && <div className="world-tags">
            <span className="world-tag" data-world="intervention"><i aria-hidden="true" />政策干预情景 · 实线</span>
            <span className="world-tag" data-world="baseline"><i aria-hidden="true" />基准情景 · 虚线</span>
          </div>}
          {plotSurface("single", "single")}
        </div>
      )}
      {hoverFrame && hoverBaseline && <div className="trend-hud" ref={card} role="tooltip">
        <div className="hud-title"><strong>第 {hoverFrame.year} 年</strong><span>{wealthLabel(hoverFrame)} 政策干预情景 <b>{(totalWan(hoverFrame) / 10000).toFixed(2)}</b> · 基准情景 <b>{(totalWan(hoverBaseline) / 10000).toFixed(2)} 亿元</b></span></div>
        <div className="hud-table" data-compare="true">
          <div className="hud-row hud-heading"><span>收入群体</span><span>政策干预情景</span><span>基准情景</span><span>政策效果</span></div>
          {hoverFrame.groups.map((group, index) => {
            const baselineGroup = hoverBaseline.groups[index];
            const change = moneyMode
              ? amountWan(group, hoverFrame) - amountWan(baselineGroup, hoverBaseline)
              : typeof group.wealthShare === "number" && typeof baselineGroup.wealthShare === "number"
                ? (group.wealthShare - baselineGroup.wealthShare) * 100
                : null;
            return <div className="hud-row" key={group.code} style={groupStyle(index, theme)} data-dim={active !== null && index !== active || undefined}>
              <span><i className="swatch" data-shape={index} aria-hidden="true" />{group.label}</span>
              <strong>{moneyMode ? money.format(amountWan(group, hoverFrame)) + " 万元" : formatShare(group.wealthShare)}</strong>
              <strong className="hud-baseline">{moneyMode ? money.format(amountWan(baselineGroup, hoverBaseline)) + " 万元" : formatShare(baselineGroup.wealthShare)}</strong>
              <strong data-direction={differenceDirection(change, moneyMode)}>{deltaLabel(change, moneyMode, true)}</strong>
            </div>;
          })}
        </div>
        <p className="hud-comparison">政策效果 = 同年同组政策干预情景 − 基准情景 · {moneyMode ? "金额差（万元）" : "占比差（百分点）"}</p>
      </div>}
      <div className="trend-footer">
        <div id="trend-legend" className="trend-legend" aria-label="趋势图图例">
          {GROUPS.map((group, index) => (
            <button type="button" key={group.code} style={groupStyle(index, theme)} data-active={active === index} aria-pressed={pinned === index}
              onFocus={() => onHover(index)} onBlur={() => onHover(null)} onPointerEnter={() => onHover(index)} onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}>
              <i className="swatch" data-shape={index} aria-hidden="true" /><span className="legend-code" aria-hidden="true">{group.code}</span>{group.label}
            </button>
          ))}
          {layout !== "effect" && moneyMode && <span className="line-key"><i /><span className="key-full">总量 · 五组合计</span><span className="key-short">总量</span></span>}
          {layout === "overlay" && <span className="line-key ghost"><i />基准情景</span>}
        </div>
        <div className="low-comparison" aria-label={"第 " + year + " 年低收入组政策效果"}>
          <span className="low-title">低收入组</span>
          <span className="line-key current-low" style={groupStyle(0, theme)}><i /><span className="low-world">政策干预情景</span><span className="low-subject"> · 低收入组</span> <strong>{lowReadout(currentLow, frames[year])}</strong></span>
          <span className="line-key ghost"><i /><span className="low-world">基准情景</span><span className="low-subject"> · 低收入组</span> <strong>{lowReadout(baselineLow, baselineFrames[year])}</strong></span>
          <span className="comparison-delta" data-direction={differenceDirection(lowDelta, moneyMode)}>政策效果 <strong>{deltaLabel(lowDelta, moneyMode, true)}</strong></span>
          {focusDelta !== null && focus !== 0 && <span className="comparison-delta" data-direction={differenceDirection(focusDelta, moneyMode)}>{GROUPS[focus].label}效果 <strong>{deltaLabel(focusDelta, moneyMode, true)}</strong></span>}
        </div>
      </div>
    </article>
  );
}
