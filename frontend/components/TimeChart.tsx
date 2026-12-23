"use client";

import { useEffect, useRef, useState } from "react";

export type ChartLine = { name: string; values: (number | null)[]; color: string; dashed?: boolean; dotted?: boolean; area?: boolean; yAxisIndex?: number };
export type ChartBand = { name: string; lower: (number | null)[]; upper: (number | null)[]; color: string; opacity: number };
const EMPTY_BANDS: ChartBand[] = [];
const PERIODS = [["1m", 4], ["3m", 13], ["6m", 26], ["1y", 52], ["2y", 104], ["all", 0]] as const;

export default function TimeChart({ dates, lines, bands = EMPTY_BANDS, height = 360, primaryAxisName = "Cases / week", secondaryAxisName, controls = false, language = "en" }: { dates: string[]; lines: ChartLine[]; bands?: ChartBand[]; height?: number; primaryAxisName?: string; secondaryAxisName?: string; controls?: boolean; language?: "en" | "id" }) {
  const host = useRef<HTMLDivElement>(null);
  const wrapper = useRef<HTMLDivElement>(null);
  const chartRef = useRef<import("echarts").ECharts | null>(null);
  const [period, setPeriod] = useState("1y");
  const locale = language === "en" ? "en-GB" : "id-ID";
  const start = PERIODS.find(([key]) => key === period)?.[1] || 0;
  useEffect(() => {
    if (!host.current || !dates.length) return;
    let live = true;
    let chart: import("echarts").ECharts | undefined;
    const observer = new ResizeObserver(() => chart?.resize());
    import("echarts").then(echarts => {
      if (!live || !host.current) return;
      chart = echarts.init(host.current, undefined, { renderer: "svg" });
      chartRef.current = chart;
      const dateFormat = new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", year: "2-digit", timeZone: "UTC" });
      const option = {
        animation: false,
        color: lines.map(line => line.color),
        textStyle: { fontFamily: "Figtree, Arial, sans-serif", color: "#343d42" },
        tooltip: { trigger: "axis", backgroundColor: "#fff", borderColor: "#d6ddde", textStyle: { color: "#22282b" },
          valueFormatter: (value: number | string) => String(value) },
        legend: { top: 0, type: "scroll", data: lines.map(line => line.name), icon: "roundRect", itemWidth: 19, itemHeight: 3, textStyle: { color: "#455056", fontSize: 12 } },
        grid: { left: 56, right: secondaryAxisName ? 58 : 26, top: 48, bottom: 70 },
        xAxis: { type: "category", data: dates, boundaryGap: false, axisTick: { show: false }, axisLine: { lineStyle: { color: "#cbd3d5" } },
          axisLabel: { color: "#697176", hideOverlap: true, formatter: (v: string) => dateFormat.format(new Date(`${v}T00:00:00Z`)) } },
        yAxis: [
          { type: "value", name: primaryAxisName, min: 0, nameTextStyle: { color: "#495054" }, axisLabel: { color: "#697176" }, splitLine: { lineStyle: { color: "#e9eff0", type: "dashed" } } },
          ...(secondaryAxisName ? [{ type: "value", name: secondaryAxisName, min: 0, nameTextStyle: { color: "#008d83" }, axisLabel: { formatter: "{value}%", color: "#008d83" }, splitLine: { show: false } }] : []),
        ],
        dataZoom: [{ type: "inside", startValue: dates[Math.max(0, dates.length - (start || dates.length))], endValue: dates.at(-1) },
          { type: "slider", bottom: 12, height: 24, borderColor: "#d6ddde", fillerColor: "#b3c9c680", handleStyle: { color: "#fff", borderColor: "#638e89" },
            selectedDataBackground: { lineStyle: { color: "#668d87" }, areaStyle: { color: "#d9e6e3" } } }],
        series: [...bands.flatMap((band, index) => [
          { name: `_${band.name}_base`, type: "line", data: band.lower, stack: `band-${index}`, showSymbol: false,
            lineStyle: { opacity: 0 }, areaStyle: { opacity: 0 }, silent: true, tooltip: { show: false }, z: 0 },
          { name: `_${band.name}_range`, type: "line", data: band.upper.map((upper, i) => upper == null || band.lower[i] == null ? null : upper - band.lower[i]!),
            stack: `band-${index}`, showSymbol: false, lineStyle: { opacity: 0 },
            areaStyle: { color: band.color, opacity: band.opacity }, silent: true, tooltip: { show: false }, z: 0 },
        ]), ...lines.map(line => ({ name: line.name, type: "line", data: line.values, yAxisIndex: line.yAxisIndex || 0, showSymbol: false, connectNulls: false, z: 3,
          itemStyle: { color: line.color }, lineStyle: { color: line.color, width: line.dashed ? 2.5 : 2.3, type: line.dotted ? "dotted" : line.dashed ? "dashed" : "solid" },
          areaStyle: line.area ? { color: line.color, opacity: 0.045 } : undefined, emphasis: { focus: "series" } }))],
      };
      chart.setOption(option);
      observer.observe(host.current);
    });
    return () => { live = false; observer.disconnect(); chart?.dispose(); chartRef.current = null; };
  }, [dates, lines, bands, primaryAxisName, secondaryAxisName, locale, start]);
  function download() {
    const url = chartRef.current?.getDataURL({ type: "svg", backgroundColor: "#fff" });
    if (!url) return;
    const link = document.createElement("a");
    link.href = url; link.download = "sinyal-national-trends.svg"; link.click();
  }
  return <div className="time-chart" ref={wrapper}>
    {controls && <div className="time-chart-tools"><div className="time-chart-periods" aria-label={language === "en" ? "Chart time range" : "Rentang waktu grafik"}>{PERIODS.map(([key]) => <button key={key} type="button" aria-pressed={period === key} onClick={() => setPeriod(key)}>{key === "all" ? language === "en" ? "All" : "Semua" : key.replace("m", language === "en" ? " mo" : " bln").replace("y", language === "en" ? " yr" : " thn")}</button>)}</div><div className="time-chart-actions"><button type="button" onClick={download}>{language === "en" ? "Download SVG" : "Unduh SVG"}</button><button type="button" onClick={() => wrapper.current?.requestFullscreen()} aria-label={language === "en" ? "View chart fullscreen" : "Lihat grafik layar penuh"}>⛶</button></div></div>}
    <div className="chart-host" style={{ height }} ref={host}/>
  </div>;
}
