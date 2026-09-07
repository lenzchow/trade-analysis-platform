import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import { isChartZoomGesture } from "../lib/chartInteraction";
import { chartGridLayout, technicalChartHeight } from "../lib/chartLayout";
import type { PatternEvent, TechnicalSnapshot } from "../lib/types";

interface Props {
  snapshot: TechnicalSnapshot;
  overlays: string[];
  panes: string[];
  selectedPatterns: string[];
  resetToken?: number;
}

const palette: Record<string, string> = { ma5: "#f0a23a", ma10: "#7f6ce6", ma15: "#36a58c", ma30: "#e96b62", ma50: "#4d8de8", ma100: "#d569ad", ma200: "#243b65", bollinger: "#8c9aaf" };
const paneLabels: Record<string, string> = { volume: "成交量", macd: "MACD", kdj: "KDJ", rsi: "RSI" };

function values(snapshot: TechnicalSnapshot, name: string): Array<number | null> {
  const value = snapshot.indicators[name];
  return Array.isArray(value) ? (value as Array<number | null>) : [];
}

export function TechnicalChart({ snapshot, overlays, panes, selectedPatterns, resetToken = 0 }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current);
    const dates = snapshot.bars.map((bar) => bar.date);
    const candle = snapshot.bars.map((bar) => [bar.open, bar.close, bar.low, bar.high]);
    const renderedPanes = panes.includes("volume") ? ["volume", ...panes.filter((name) => name !== "volume")] : [...panes];
    const paneCount = renderedPanes.length;
    const grids = chartGridLayout(paneCount).map((layout) => ({ left: 76, right: 28, backgroundColor: "#0d192a", borderColor: "#3a5374", borderWidth: 1, ...layout }));
    const xAxes = grids.map((_, index) => ({ type: "category", data: dates, gridIndex: index, boundaryGap: true, axisLabel: { show: index === grids.length - 1, color: "#93a1b4", fontSize: 10, hideOverlap: true }, axisLine: { lineStyle: { color: "#34455f" } }, axisTick: { show: false }, splitLine: { show: false } }));
    const yAxes = grids.map((_, index) => ({ type: "value", gridIndex: index, scale: true, axisLabel: { color: "#93a1b4", fontSize: 10 }, axisLine: { show: false }, splitLine: { lineStyle: { color: "#26364e" } } }));
    const series: echarts.SeriesOption[] = [{ type: "candlestick", name: "价格", xAxisIndex: 0, yAxisIndex: 0, data: candle, itemStyle: { color: "#ed5c67", color0: "#19a47e", borderColor: "#ed5c67", borderColor0: "#19a47e" } }];
    overlays.forEach((name) => {
      if (name === "bollinger") {
        const band = snapshot.indicators.bollinger;
        if (!band || Array.isArray(band)) return;
        ["middle", "upper", "lower"].forEach((line) => series.push({ type: "line", name: `布林${line}`, xAxisIndex: 0, yAxisIndex: 0, showSymbol: false, data: band[line]?.map((value) => value ?? "-"), lineStyle: { color: line === "middle" ? palette.bollinger : "#647894", width: line === "middle" ? 1.4 : 1, type: line === "middle" ? "solid" : "dashed" } }));
      } else {
        series.push({ type: "line", name, xAxisIndex: 0, yAxisIndex: 0, showSymbol: false, data: values(snapshot, name).map((value) => value ?? "-"), lineStyle: { color: palette[name] ?? "#4d8de8", width: name === "ma200" ? 2 : 1.4 } });
      }
    });
    let paneIndex = 1;
    renderedPanes.forEach((name) => {
      if (name === "volume") {
        series.push({ type: "bar", name: "成交量", xAxisIndex: paneIndex, yAxisIndex: paneIndex, data: snapshot.bars.map((bar) => bar.volume), itemStyle: { color: "#567aa8", opacity: 0.78 } });
        paneIndex += 1;
        return;
      }
      const indicator = snapshot.indicators[name];
      if (!indicator || Array.isArray(indicator)) {
        paneIndex += 1;
        return;
      }
      Object.entries(indicator).forEach(([key, data]) => {
        const seriesName = name === "macd" ? key === "dif" ? "MACD DIF" : key === "signal" ? "MACD DEA" : "MACD 柱" : `${name}-${key}`;
        if (name === "macd" && key === "histogram") {
          series.push({ type: "bar", name: seriesName, xAxisIndex: paneIndex, yAxisIndex: paneIndex, data: data.map((value) => value == null ? "-" : { value, itemStyle: { color: value >= 0 ? "#49ad5b" : "#ed5c67" } }), barMaxWidth: 9, barMinHeight: 1 });
          return;
        }
        series.push({ type: "line", name: seriesName, xAxisIndex: paneIndex, yAxisIndex: paneIndex, showSymbol: false, data: data.map((value) => value ?? "-"), lineStyle: { color: key === "signal" || key === "d" ? "#e96b62" : "#4d8de8", width: 1.4 } });
      });
      if (name === "macd") series.push({ type: "line", name: "MACD 零轴", xAxisIndex: paneIndex, yAxisIndex: paneIndex, showSymbol: false, data: dates.map(() => 0), lineStyle: { color: "#71839f", type: "dashed", width: 1 } });
      if (name === "rsi") {
        series.push({ type: "line", name: "RSI-70", xAxisIndex: paneIndex, yAxisIndex: paneIndex, data: dates.map(() => 70), showSymbol: false, lineStyle: { color: "#71839f", type: "dashed" } });
        series.push({ type: "line", name: "RSI-30", xAxisIndex: paneIndex, yAxisIndex: paneIndex, data: dates.map(() => 30), showSymbol: false, lineStyle: { color: "#71839f", type: "dashed" } });
      }
      paneIndex += 1;
    });
    const selected = new Set(selectedPatterns);
    const markData = snapshot.patterns.filter((event: PatternEvent) => selected.has(event.name)).map((event) => ({ name: event.label, coord: [event.date, snapshot.bars.find((bar) => bar.date === event.date)?.low ?? 0], value: event.label, itemStyle: { color: event.direction === "bearish" ? "#ed5c67" : "#19a47e" } }));
    if (markData.length) (series[0] as echarts.CandlestickSeriesOption).markPoint = { symbol: "pin", symbolSize: 34, label: { fontSize: 9, color: "#fff" }, data: markData };
    chart.setOption({ animation: false, backgroundColor: "#101b2c", tooltip: { trigger: "axis", axisPointer: { type: "cross", crossStyle: { color: "#8aa0be" } }, backgroundColor: "#17253b", borderColor: "#344b6c", textStyle: { color: "#e8eef8", fontSize: 12 }, formatter: (params: Array<{ dataIndex?: number }>) => { const index = params[0]?.dataIndex ?? 0; const bar = snapshot.bars[index]; const previous = snapshot.bars[index - 1]; const change = previous?.close ? (bar.close - previous.close) / previous.close : 0; return `${bar.date}<br/>开 ${bar.open.toFixed(2)}　高 ${bar.high.toFixed(2)}<br/>低 ${bar.low.toFixed(2)}　收 <b>${bar.close.toFixed(2)}</b><br/>涨跌 ${(change * 100).toFixed(2)}%`; } }, legend: { top: 4, left: 12, type: "scroll", textStyle: { color: "#b5c3d8", fontSize: 11 } }, grid: grids, xAxis: xAxes, yAxis: yAxes, dataZoom: [{ type: "slider", xAxisIndex: xAxes.map((_, index) => index), bottom: 7, height: 18, borderColor: "#2d405c", backgroundColor: "#17263c", fillerColor: "#385b83", handleStyle: { color: "#9cb5d7" }, textStyle: { color: "#8ea2be", fontSize: 10 } }], graphic: grids.map((layout, index) => ({ type: "text", left: 12, top: layout.top + 4, silent: true, style: { text: index === 0 ? "价格 / K线" : paneLabels[renderedPanes[index - 1]] ?? "指标", fill: "#b8c7db", font: "600 11px Inter, sans-serif", backgroundColor: "#162844", padding: [3, 6], borderRadius: 3 } })), series });
    const handleWheel = (event: WheelEvent) => {
      if (!isChartZoomGesture(event)) return;
      event.preventDefault();
      const current = (chart.getOption().dataZoom as Array<{ start?: number; end?: number }> | undefined)?.[0];
      const start = Number.isFinite(current?.start) ? current?.start ?? 0 : 0;
      const end = Number.isFinite(current?.end) ? current?.end ?? 100 : 100;
      const span = Math.max(5, end - start);
      const nextSpan = Math.min(100, Math.max(5, span * (event.deltaY < 0 ? 0.85 : 1.15)));
      const rect = ref.current?.getBoundingClientRect();
      const usableWidth = rect ? Math.max(1, rect.width - 104) : 1;
      const pointerRatio = rect ? Math.min(1, Math.max(0, (event.clientX - rect.left - 76) / usableWidth)) : 0.5;
      const pointerPosition = start + pointerRatio * span;
      const nextStart = Math.min(100 - nextSpan, Math.max(0, pointerPosition - pointerRatio * nextSpan));
      chart.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, start: nextStart, end: nextStart + nextSpan });
    };
    ref.current.addEventListener("wheel", handleWheel, { passive: false });
    chart.getZr().on("dblclick", () => chart.dispatchAction({ type: "dataZoom", start: 0, end: 100 }));
    const resize = () => chart.resize();
    window.addEventListener("resize", resize);
    return () => { ref.current?.removeEventListener("wheel", handleWheel); window.removeEventListener("resize", resize); chart.dispose(); };
  }, [snapshot, overlays, panes, selectedPatterns, resetToken]);
  return <div ref={ref} className="technical-chart" style={{ height: `${technicalChartHeight(panes.length)}px` }} aria-label="可缩放股价与技术指标图表" />;
}
