import { useEffect, useRef } from "react";
import type { PointerEvent } from "react";
import type { LineSeriesOption } from "echarts/charts";
import type { GridComponentOption, TooltipComponentOption } from "echarts/components";
import type { ComposeOption } from "echarts/core";
import { init } from "./echarts";
import { GROUPS, LAST_YEAR, money, percent, shareDifference } from "./data";
import type { ChartMode, Theme, YearFrame } from "./data";
import { groupColor, groupStyle, palette } from "./visuals";
import type { GroupInteraction } from "./visuals";

type Options = ComposeOption<LineSeriesOption | GridComponentOption | TooltipComponentOption>;
const GRID = { left: 52, right: 25, top: 31, bottom: 27 };

interface TrendProps {
  frames: YearFrame[];
  comparison: { label: string; frames: YearFrame[] } | null;
  year: number;
  mode: ChartMode;
  theme: Theme;
  reducedMotion: boolean;
  intervention: number | null;
  policyPath: string | null;
  pulse: boolean;
  interaction: GroupInteraction;
  onMode: (mode: ChartMode) => void;
  onYear: (year: number) => void;
}

export function TrendChart({ frames, comparison, year, mode, theme, reducedMotion, intervention, policyPath, pulse, interaction, onMode, onYear }: TrendProps) {
  const { active, pinned, onHover, onPin } = interaction;
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<ReturnType<typeof init> | null>(null);
  const colors = palette[theme];
  const moneyMode = mode === "amount";
  const lowMode = mode === "low";
  const lowValues = lowMode ? [...frames, ...(comparison?.frames ?? [])].map(frame => frame.groups[0].wealthShare * 100) : [];
  const min = lowMode ? Math.max(0, Math.floor(Math.min(...lowValues) - .25)) : 0;
  const max = lowMode ? Math.ceil(Math.max(...lowValues) + .25)
    : moneyMode ? Math.ceil(Math.max(...frames.map(frame => frame.totalAssets)) / 40000) * 4 : 100;
  const markerValue = (frame: YearFrame) => lowMode ? frame.groups[0].wealthShare * 100 : moneyMode ? frame.totalAssets / 10000 : 100;
  const eventLevel = intervention === null ? 0 : (markerValue(frames[intervention]) - min) / (max - min);
  const totalsLabel = "总量 · 五组合计";
  const ghostLabel = comparison && comparison.label + " · 低收入组";
  const currentLow = frames[year].groups[0];
  const comparisonLow = comparison?.frames[year].groups[0];
  const delta = comparisonLow ? (moneyMode
    ? Math.round(currentLow.assets) - Math.round(comparisonLow.assets)
    : shareDifference(currentLow.wealthShare, comparisonLow.wealthShare)) : 0;
  const lowReadout = (group: typeof currentLow) => moneyMode ? money.format(group.assets) + " 万元" : percent.format(group.wealthShare);
  const groupMeasure = (frame: YearFrame, index: number) => moneyMode ? frame.groups[index].assets / 10000 : frame.groups[index].wealthShare * 100;
  const series: LineSeriesOption[] = (lowMode ? GROUPS.slice(0, 1) : GROUPS).map((group, index) => {
    const color = groupColor(index, theme);
    const dim = active !== null && index !== active;
    return {
      id: group.code, name: group.label, type: "line", stack: "wealth",
      showSymbol: false, itemStyle: { color },
      lineStyle: { color, width: lowMode || active === index ? 2.4 : index < 2 ? 1.7 : 1, opacity: dim && !lowMode ? .57 : .95 },
      areaStyle: lowMode ? undefined : {
        color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color }, { offset: 1, color: color + "32" }] },
        opacity: dim ? .25 : index < 2 ? .88 : theme === "console" ? .63 : .71,
      },
      emphasis: { disabled: true },
      data: frames.map(frame => [frame.year, groupMeasure(frame, index)]),
    };
  });
  if (comparison && ghostLabel) {
    series.push({
      id: "comparison", name: ghostLabel, type: "line", showSymbol: false, z: 6,
      lineStyle: { color: colors.ghost, type: "dashed", width: 1.7, shadowBlur: 3, shadowColor: colors.background },
      data: comparison.frames.map(frame => [frame.year, groupMeasure(frame, 0)]),
    });
  }
  series.push({
    id: "total", name: totalsLabel, type: "line", showSymbol: false, z: 8,
    data: frames.map(frame => [frame.year, markerValue(frame)]),
    lineStyle: { color: colors.line, width: 2, opacity: moneyMode ? 1 : 0, shadowBlur: theme === "console" ? 8 : 0, shadowColor: colors.line },
    markPoint: {
      symbol: "circle", symbolSize: 8, silent: true, label: { show: false },
      data: [
        { name: "当前年份", coord: [year, markerValue(frames[year])], itemStyle: { color: colors.line } },
        ...(intervention === null ? [] : [{
          name: "政策生效", coord: [intervention, markerValue(frames[intervention])] as [number, number],
          symbolSize: 12, itemStyle: { color: colors.marker, borderColor: colors.background, borderWidth: 2, shadowBlur: 14, shadowColor: colors.marker },
        }]),
      ],
    },
    markLine: {
      symbol: "none", silent: true, animation: false,
      data: [
        { xAxis: year, lineStyle: { color: colors.line, type: "solid", opacity: .45 }, label: { show: false } },
        ...(intervention === null ? [] : [{
          xAxis: intervention, lineStyle: { color: colors.marker, type: "solid" as const, width: 1.5 },
          label: { show: true, formatter: "干预 " + intervention + " 年", color: colors.marker, fontSize: 16, position: "end" as const },
        }]),
      ],
    },
  });

  const options: Options = {
    animation: !reducedMotion, animationDuration: 550, animationDurationUpdate: 0,
    textStyle: { fontFamily: "IBM Plex Mono, Microsoft YaHei, PingFang SC, monospace" },
    grid: GRID,
    xAxis: {
      type: "value", min: 0, max: LAST_YEAR, interval: 10,
      axisTick: { show: true, lineStyle: { color: colors.grid } }, axisLine: { lineStyle: { color: colors.grid } },
      axisLabel: { color: colors.text, fontSize: 16 },
      splitLine: { show: true, lineStyle: { color: colors.grid, opacity: .55 } },
    },
    yAxis: {
      type: "value", min, max, interval: lowMode ? 1 : max / 4, name: moneyMode ? "亿元" : lowMode ? "低收入组资产占比" : "占比",
      nameTextStyle: { color: colors.text, fontSize: 18 },
      axisLabel: { color: colors.text, fontSize: 16, formatter: moneyMode ? "{value}" : "{value}%" },
      axisLine: { show: false }, splitLine: { lineStyle: { color: colors.grid } },
    },
    tooltip: {
      trigger: "axis", confine: true, backgroundColor: colors.tooltip, borderColor: colors.grid, borderWidth: 1, transitionDuration: 0,
      textStyle: { color: colors.text, fontSize: 14 },
      formatter: params => {
        const point = Array.isArray(params) ? params[0] : params;
        const position = point?.dataIndex;
        if (position === undefined || !frames[position]) return "";
        const frame = frames[position];
        const rows = frame.groups.map((group, index) =>
          '<div class="hud-row"><span style="color:' + groupColor(index, theme) + '">■</span><span>' + group.label + "</span><strong>" +
          money.format(group.assets) + " 万元</strong><strong>" + percent.format(group.wealthShare) + "</strong></div>",
        );
        const ghost = comparison && comparison.frames[position].groups[0];
        const comparisonText = ghost && ghostLabel
          ? '<div class="hud-comparison">' + ghostLabel + "　" + (moneyMode ? money.format(ghost.assets) + " 万元" : percent.format(ghost.wealthShare)) + "</div>"
          : "";
        return '<div class="hud-title">第 ' + position + " 年 · " + (frame.totalAssets / 10000).toFixed(2) + " 亿元 · 五组资产合计</div>" + rows.join("") + (comparisonText || "");
      },
    },
    series,
  };

  useEffect(() => {
    const element = host.current!;
    const instance = init(element, undefined, { renderer: "canvas" });
    chart.current = instance;
    const observer = new ResizeObserver(() => instance.resize());
    observer.observe(element);
    return () => {
      observer.disconnect();
      instance.dispose();
      chart.current = null;
    };
  }, []);

  useEffect(() => { chart.current?.setOption(options, { replaceMerge: ["series"] }); }, [options]);

  function locate(event: PointerEvent<HTMLDivElement> | React.MouseEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const x = (event.clientX - box.left - GRID.left) / (box.width - GRID.left - GRID.right);
    const y = (box.bottom - GRID.bottom - event.clientY) / (box.height - GRID.top - GRID.bottom);
    return { index: Math.round(Math.max(0, Math.min(1, x)) * LAST_YEAR), x, y };
  }

  return (
    <article className="module trend-panel">
      <div className="panel-heading">
        <div><p className="module-label">01 / WEALTH DYNAMICS</p><h2>{lowMode ? "低收入组财富占比对照" : "财富长期演化"}</h2>
          {policyPath && intervention !== null && <p className="policy-path"><b>{year < intervention ? "第 " + intervention + " 年起" : "政策路径"}</b> {policyPath}</p>}
        </div>
        <dl className="trend-reading" aria-label="本年关键读数">
          <div><dt>家庭总资产</dt><dd>{(frames[year].totalAssets / 10000).toFixed(2)} <small>亿元</small></dd></div>
          <div><dt>低收入组资产占比</dt><dd>{percent.format(currentLow.wealthShare)}</dd></div>
        </dl>
        <div className="segmented" role="group" aria-label="趋势图单位">
          <button type="button" data-mode="amount" aria-pressed={moneyMode} onClick={() => onMode("amount")}>金额</button>
          <button type="button" data-mode="share" aria-pressed={mode === "share"} onClick={() => onMode("share")}>占比</button>
          <button type="button" data-mode="low" aria-pressed={lowMode} onClick={() => onMode("low")}>低收入组对照</button>
        </div>
      </div>
      <div className="plot">
        <div ref={host} id="trend" role="img" aria-label="五组资产趋势。用时间轴选择年份，按图例高亮收入组。"
          onClick={event => onYear(locate(event).index)} onPointerLeave={() => onHover(null)}
          onPointerMove={event => {
            const { x, y, index } = locate(event);
            if (x < 0 || x > 1 || y < 0) { onHover(null); return; }
            if (lowMode) { onHover(0); return; }
            let ceiling = 0;
            const selected = GROUPS.findIndex((_, groupIndex) => {
              ceiling += groupMeasure(frames[index], groupIndex);
              return y * max <= ceiling;
            });
            onHover(selected < 0 ? null : selected);
          }} />
        {intervention !== null && pulse && !reducedMotion && <span key={intervention} className="policy-pulse" aria-hidden="true" style={{
          left: `calc(${GRID.left}px + (100% - ${GRID.left + GRID.right}px) * ${intervention / LAST_YEAR})`,
          top: `calc(${GRID.top}px + (100% - ${GRID.top + GRID.bottom}px) * ${1 - eventLevel})`,
        }} />}
      </div>
      <div className="trend-footer">
      {!lowMode && <div id="trend-legend" className="trend-legend" aria-label="趋势图图例">
        {GROUPS.map((group, index) => (
          <button type="button" key={group.code} style={groupStyle(index, theme)} data-active={active === index} aria-pressed={pinned === index}
            onFocus={() => onHover(index)} onBlur={() => onHover(null)} onPointerEnter={() => onHover(index)} onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}>
            <i className="swatch" aria-hidden="true" />{group.label}
          </button>
        ))}
        {moneyMode && <span className="line-key"><i />{totalsLabel}</span>}
      </div>}
      {comparisonLow && ghostLabel && <div className="low-comparison" aria-label={"第 " + year + " 年低收入组对比"}>
        <span className="line-key current-low" style={groupStyle(0, theme)}><i />当前 · 低收入组 <strong>{lowReadout(currentLow)}</strong></span>
        <span className="line-key ghost"><i />{ghostLabel} <strong>{lowReadout(comparisonLow)}</strong></span>
        <span className="comparison-delta">同年差值 <strong>{delta > 0 ? "+" : ""}{moneyMode ? money.format(delta) + " 万元" : delta.toFixed(1) + " 个百分点"}</strong></span>
      </div>}
      {lowMode && <span className="helper">纵轴为低收入组资产占比，按本视图范围显示。</span>}
      </div>
    </article>
  );
}
