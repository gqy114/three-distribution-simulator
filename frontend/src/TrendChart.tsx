import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent } from "react";
import type { LineSeriesOption } from "echarts/charts";
import type { GridComponentOption } from "echarts/components";
import type { ComposeOption } from "echarts/core";
import { init } from "./echarts";
import { GROUPS, LAST_YEAR, money, percent, shareDifference } from "./data";
import type { ChartMode, Theme, YearFrame } from "./data";
import { groupColor, groupStyle, palette } from "./visuals";
import type { GroupInteraction } from "./visuals";

type Options = ComposeOption<LineSeriesOption | GridComponentOption>;
const BASE_GRID = { left: 52, right: 25, top: 26, bottom: 22 };

function difference(now: number, reference: number, moneyMode: boolean) {
  return moneyMode ? Math.round(now) - Math.round(reference) : shareDifference(now, reference);
}

function deltaLabel(delta: number, moneyMode: boolean, arrows = false) {
  const magnitude = moneyMode ? money.format(Math.abs(delta)) + " 万元" : Math.abs(delta).toFixed(1) + " 个百分点";
  if (!delta) return arrows ? "持平" : magnitude;
  return (arrows ? delta > 0 ? "▲ " : "▼ " : delta > 0 ? "+" : "−") + magnitude;
}

interface TrendProps {
  frames: YearFrame[];
  comparison: { label: string; frames: YearFrame[] } | null;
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
  interaction: GroupInteraction;
  onMode: (mode: ChartMode) => void;
  onYear: (year: number) => void;
}

export function TrendChart({ frames, comparison, year, position, mode, theme, animateIntro, reducedMotion, fontScale, intervention, policyPath, pulse, interaction, onMode, onYear }: TrendProps) {
  const { active, pinned, onHover, onPin } = interaction;
  const grid = {
    left: Math.round(BASE_GRID.left * fontScale), right: Math.round(BASE_GRID.right * fontScale),
    top: Math.round(BASE_GRID.top * fontScale), bottom: Math.round(BASE_GRID.bottom * fontScale),
  };
  const plotInset = `${grid.top}px ${grid.right}px ${grid.bottom}px ${grid.left}px`;
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<ReturnType<typeof init> | null>(null);
  const colors = palette[theme];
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
    const observer = new ResizeObserver(place);
    observer.observe(card.current);
    window.addEventListener("resize", place);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", place);
    };
  }, [point]);
  const moneyMode = mode === "amount";
  const lowMode = mode === "low";
  const lowValues = lowMode ? [...frames, ...(comparison?.frames ?? [])].map(frame => frame.groups[0].wealthShare * 100) : [];
  const min = lowMode ? Math.max(0, Math.floor((Math.min(...lowValues) - .15) * 2) / 2) : 0;
  const max = lowMode ? Math.ceil((Math.max(...lowValues) + .15) * 2) / 2
    : moneyMode ? Math.ceil(Math.max(...frames.map(frame => frame.totalAssets)) / 40000) * 4 : 100;
  const markerValue = useCallback((frame: YearFrame) => lowMode ? frame.groups[0].wealthShare * 100 : moneyMode ? frame.totalAssets / 10000 : 100, [lowMode, moneyMode]);
  const eventLevel = intervention === null ? 0 : (markerValue(frames[intervention]) - min) / (max - min);
  const currentValue = markerValue(frames[year]);
  const nextValue = markerValue(frames[Math.min(year + 1, LAST_YEAR)]);
  const playheadLevel = (currentValue + (nextValue - currentValue) * (position - year) - min) / (max - min);
  const totalsLabel = "总量 · 五组合计";
  const ghostLabel = comparison && "对照 · " + comparison.label + " · 低收入组";
  const currentLow = frames[year].groups[0];
  const comparisonLow = comparison?.frames[year].groups[0];
  const lowDelta = (a: typeof currentLow, b: typeof currentLow) => moneyMode
    ? difference(a.assets, b.assets, true) : difference(a.wealthShare, b.wealthShare, false);
  const delta = comparisonLow ? lowDelta(currentLow, comparisonLow) : 0;
  const hoverFrame = point ? frames[point.year] : null;
  const hoverReference = point ? comparison?.frames[point.year] : null;
  const lowReadout = (group: typeof currentLow) => moneyMode ? money.format(group.assets) + " 万元" : percent.format(group.wealthShare);
  const groupMeasure = useCallback((frame: YearFrame, index: number) => moneyMode ? frame.groups[index].assets / 10000 : frame.groups[index].wealthShare * 100, [moneyMode]);
  const options: Options = useMemo(() => {
    const series: LineSeriesOption[] = (lowMode ? GROUPS.slice(0, 1) : GROUPS).map((group, index) => {
      const color = groupColor(index, theme);
      const dim = active !== null && index !== active;
      return {
        id: group.code, name: group.label, type: "line", stack: "wealth", zlevel: 1,
        showSymbol: false, itemStyle: { color },
        lineStyle: { color, width: lowMode || active === index ? 2.8 : index < 2 ? 1.9 : 1.3, opacity: dim && !lowMode ? .56 : 1 },
        areaStyle: lowMode ? undefined : {
          color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color }, { offset: 1, color: color + (index < 2 ? "bd" : "77") }] },
          opacity: dim ? .24 : active === index || index < 2 ? .92 : .59,
        },
        emphasis: { disabled: true },
        data: frames.map(frame => [frame.year, groupMeasure(frame, index)]),
      };
    });
    if (comparison && ghostLabel && lowMode) {
      series.push({
        id: "comparison", name: ghostLabel, type: "line", showSymbol: false, zlevel: 1, z: 6,
        lineStyle: { color: colors.ghost, type: "dashed", width: 2, shadowBlur: 3, shadowColor: colors.background },
        data: comparison.frames.map(frame => [frame.year, groupMeasure(frame, 0)]),
      });
    }
    series.push({
      id: "total", name: totalsLabel, type: "line", showSymbol: false, zlevel: 1, z: 8,
      data: frames.map(frame => [frame.year, markerValue(frame)]),
      lineStyle: { color: colors.line, width: 2, opacity: moneyMode ? 1 : 0, shadowBlur: theme === "console" ? 8 : 0, shadowColor: colors.line },
      markPoint: {
        symbol: "circle", symbolSize: 8, silent: true, label: { show: false },
        data: intervention === null ? [] : [{
            name: "政策生效", coord: [intervention, markerValue(frames[intervention])] as [number, number],
            symbolSize: 12, itemStyle: { color: colors.marker, borderColor: colors.background, borderWidth: 2, shadowBlur: 14, shadowColor: colors.marker },
          }],
      },
      markLine: {
        symbol: "none", silent: true, animation: false,
        data: intervention === null ? [] : [{
            xAxis: intervention, lineStyle: { color: colors.marker, type: "solid" as const, width: 1.5 },
            label: { show: false },
          }],
      },
    });

    return {
      animation: false,
      textStyle: { fontFamily: "IBM Plex Mono, Microsoft YaHei, PingFang SC, monospace" },
      grid,
      xAxis: {
        type: "value", min: 0, max: LAST_YEAR, interval: 10,
        axisTick: { show: true, lineStyle: { color: colors.grid } }, axisLine: { lineStyle: { color: colors.grid } },
        axisLabel: { color: colors.text, fontSize: Math.round(16 * fontScale) },
        splitLine: { show: true, lineStyle: { color: colors.grid, opacity: .3 } },
      },
      yAxis: {
        type: "value", min, max, interval: lowMode ? Math.max(.5, Math.ceil((max - min) / 2) / 2) : max / 4, name: moneyMode ? "亿元" : lowMode ? "低收入组资产占比" : "占比",
        nameTextStyle: { color: colors.text, fontSize: Math.round(18 * fontScale) },
        axisLabel: { color: colors.text, fontSize: Math.round(16 * fontScale), formatter: moneyMode ? "{value}" : "{value}%" },
        axisLine: { show: false }, splitLine: { lineStyle: { color: colors.grid } },
      },
      series,
    };
  }, [active, colors, comparison, fontScale, frames, ghostLabel, groupMeasure, intervention, lowMode, markerValue, max, min, moneyMode, theme]);

  useEffect(() => {
    const element = host.current!;
    const instance = init(element, undefined, { renderer: "canvas" });
    chart.current = instance;
    const observer = new ResizeObserver(() => {
      const { clientWidth, clientHeight } = element;
      if (clientWidth && clientHeight && (clientWidth !== instance.getWidth() || clientHeight !== instance.getHeight())) {
        instance.resize();
      }
    });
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
    const x = (event.clientX - box.left - grid.left) / (box.width - grid.left - grid.right);
    const y = (box.bottom - grid.bottom - event.clientY) / (box.height - grid.top - grid.bottom);
    if (x < 0 || x > 1 || y < 0 || y > 1) return null;
    const index = Math.round(x * LAST_YEAR);
    let ceiling = 0;
    const group = lowMode ? 0 : GROUPS.findIndex((_, row) => {
      ceiling += groupMeasure(frames[index], row);
      return y * max <= ceiling;
    });
    return { index, group };
  }

  return (
    <article className="module trend-panel">
      <div className="panel-heading">
        <div><h2>{lowMode ? "低收入组财富占比对照" : "财富长期演化"}</h2>
          {policyPath && intervention !== null && <p className="policy-path"><b>{year < intervention ? "第 " + intervention + " 年起" : "政策路径"}</b> {policyPath}</p>}
        </div>
        <dl className="trend-reading" aria-label="本年关键读数">
          <div><dt>家庭总资产</dt><dd>{(frames[year].totalAssets / 10000).toFixed(2)} <small>亿元</small></dd></div>
          <div><dt>低收入组财富占比</dt><dd>{percent.format(currentLow.wealthShare)}</dd></div>
          <div><dt>中等收入组户数占比</dt><dd>{percent.format(frames[year].groups[2].householdShare)}</dd></div>
        </dl>
        <div className="segmented" role="group" aria-label="趋势图单位">
          <button type="button" data-mode="amount" aria-pressed={moneyMode} onClick={() => onMode("amount")}>金额</button>
          <button type="button" data-mode="share" aria-pressed={mode === "share"} onClick={() => onMode("share")}>占比</button>
          <button type="button" data-mode="low" aria-pressed={lowMode} disabled={!comparison} title={comparison ? "放大查看两种情景的低收入组财富占比" : "先选择一个对照情景"} onClick={() => onMode("low")}>低收入组对照</button>
        </div>
      </div>
      <div className="plot">
        {intervention !== null && <div className="policy-periods" aria-hidden="true" style={{ inset: plotInset }}>
          <div className="policy-before" style={{ width: intervention / LAST_YEAR * 100 + "%" }} />
        </div>}
        <div ref={host} id="trend" data-intro={animateIntro && !reducedMotion || undefined}
          role="img" aria-label="五组资产趋势。用时间轴选择年份，点击图层或图例高亮收入组。"
          onClick={event => {
            const hit = locate(event);
            if (!hit) return;
            if (hit.group >= 0) onPin(hit.group);
            else onYear(hit.index);
          }}
          onPointerLeave={() => { setPoint(null); onHover(null); }}
          onPointerMove={event => {
            const hit = locate(event);
            setPoint(hit ? { x: event.clientX, y: event.clientY, year: hit.index } : null);
            onHover(hit && hit.group >= 0 ? hit.group : null);
          }} />
        {intervention !== null && <div className="policy-axis-label" style={{ insetInline: `${grid.left}px ${grid.right}px` }}>
          <span style={{ left: `clamp(3.6rem, ${intervention / LAST_YEAR * 100}%, calc(100% - 3.6rem))` }}>政策 · 第 {intervention} 年</span>
        </div>}
        {hoverFrame && <div className="trend-hud" ref={card} role="tooltip">
          <div className="hud-title"><strong>第 {hoverFrame.year} 年</strong><span>家庭总资产 <b>{(hoverFrame.totalAssets / 10000).toFixed(2)} 亿元</b></span></div>
          <div className="hud-table" data-compare={!!hoverReference}>
            <div className="hud-row hud-heading"><span>收入群体</span><span>资产金额</span><span>占比</span>{hoverReference && <span>同年差值</span>}</div>
            {hoverFrame.groups.map((group, index) => {
              const change = hoverReference ? lowDelta(group, hoverReference.groups[index]) : 0;
              return <div className="hud-row" key={group.code} style={groupStyle(index, theme)}>
                <span><i className="swatch" data-shape={index} aria-hidden="true" />{group.label}</span>
                <strong>{money.format(group.assets)} 万元</strong><strong>{percent.format(group.wealthShare)}</strong>
                {hoverReference && <strong data-direction={Math.sign(change)}>{deltaLabel(change, moneyMode, true)}</strong>}
              </div>;
            })}
          </div>
          {hoverReference && <p className="hud-comparison">对照 {comparison?.label} · 同年{moneyMode ? "金额" : "占比"}差值</p>}
        </div>}
        {intervention !== null && pulse && !reducedMotion && <span key={intervention} className="policy-pulse" aria-hidden="true" style={{
          left: `calc(${grid.left}px + (100% - ${grid.left + grid.right}px) * ${intervention / LAST_YEAR})`,
          top: `calc(${grid.top}px + (100% - ${grid.top + grid.bottom}px) * ${1 - eventLevel})`,
        }} />}
        <div className="trend-playhead" aria-hidden="true" style={{
          inset: plotInset,
        }}>
          <span style={{ left: position / LAST_YEAR * 100 + "%" }}>
            <i style={{ top: (1 - playheadLevel) * 100 + "%" }} />
          </span>
        </div>
      </div>
      <div className="trend-footer">
      {!lowMode && <div id="trend-legend" className="trend-legend" aria-label="趋势图图例">
        {GROUPS.map((group, index) => (
          <button type="button" key={group.code} style={groupStyle(index, theme)} data-active={active === index} aria-pressed={pinned === index}
            onFocus={() => onHover(index)} onBlur={() => onHover(null)} onPointerEnter={() => onHover(index)} onPointerLeave={() => onHover(null)} onClick={() => onPin(index)}>
            <i className="swatch" data-shape={index} aria-hidden="true" /><span className="legend-code" aria-hidden="true">{group.code}</span>{group.label}
          </button>
        ))}
        {moneyMode && <span className="line-key"><i />{totalsLabel}</span>}
      </div>}
      {comparisonLow && ghostLabel && <div className="low-comparison" aria-label={"第 " + year + " 年低收入组对比"}>
        <span className="line-key current-low" style={groupStyle(0, theme)}><i />当前 · 低收入组 <strong>{lowReadout(currentLow)}</strong></span>
        <span className="line-key ghost"><i />{ghostLabel} <strong>{lowReadout(comparisonLow)}</strong></span>
        <span className="comparison-delta">同年差值 <strong>{deltaLabel(delta, moneyMode)}</strong></span>
      </div>}
      </div>
    </article>
  );
}
