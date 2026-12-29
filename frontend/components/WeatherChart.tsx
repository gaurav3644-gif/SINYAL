"use client";

import { useEffect, useRef } from "react";
import type { Language } from "@/lib/types";

export type WeatherDay = {
  date: string;
  condition: string | null;
  high_c: number | null;
  low_c: number | null;
  rain_chance_pct: number | null;
};

export function weatherDayLabel(value: string, language: Language) {
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat(language === "en" ? "en-GB" : "id-ID", {
    weekday: "short", day: "numeric", month: "short", timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, day)));
}

export default function WeatherChart({ days, language }: { days: WeatherDay[]; language: Language }) {
  const host = useRef<HTMLDivElement>(null);
  const en = language === "en";

  useEffect(() => {
    if (!host.current || !days.length) return;
    let live = true;
    let chart: import("echarts").ECharts | undefined;
    const observer = new ResizeObserver(() => chart?.resize());
    import("echarts").then(echarts => {
      if (!live || !host.current) return;
      chart = echarts.init(host.current, undefined, { renderer: "svg" });
      chart.setOption({
        animation: false,
        textStyle: { fontFamily: "Figtree, Arial, sans-serif", color: "#343d42" },
        legend: { top: 0, left: 0, itemWidth: 20, itemHeight: 9, textStyle: { color: "#455056", fontSize: 12 } },
        tooltip: { trigger: "axis", backgroundColor: "#fff", borderColor: "#d6ddde", textStyle: { color: "#22282b" } },
        grid: { left: 48, right: 48, top: 48, bottom: 42 },
        xAxis: { type: "category", boundaryGap: true, data: days.map(day => weatherDayLabel(day.date, language)),
          axisTick: { show: false }, axisLine: { lineStyle: { color: "#cbd3d5" } },
          axisLabel: { color: "#596568", interval: 0, fontSize: 11 } },
        yAxis: [
          { type: "value", name: "°C", nameTextStyle: { color: "#596568" }, axisLabel: { formatter: "{value}°", color: "#596568" },
            splitLine: { lineStyle: { color: "#e9eff0", type: "dashed" } }, scale: true },
          { type: "value", name: "%", min: 0, max: 100, nameTextStyle: { color: "#376c83" },
            axisLabel: { formatter: "{value}%", color: "#376c83" }, splitLine: { show: false } },
        ],
        series: [
          { name: en ? "High °C" : "Maks °C", type: "line", data: days.map(day => day.high_c),
            itemStyle: { color: "#bb5b36" }, lineStyle: { color: "#bb5b36", width: 2.5 }, symbolSize: 7,
            connectNulls: false, z: 3 },
          { name: en ? "Low °C" : "Min °C", type: "line", data: days.map(day => day.low_c),
            itemStyle: { color: "#485c71" }, lineStyle: { color: "#485c71", width: 2.5 }, symbolSize: 7,
            connectNulls: false, z: 3 },
          { name: en ? "Daytime rain chance %" : "Peluang hujan siang %", type: "bar", yAxisIndex: 1,
            data: days.map(day => day.rain_chance_pct), barMaxWidth: 26,
            itemStyle: { color: "#92bbce", opacity: 0.8 }, z: 1 },
        ],
      });
      observer.observe(host.current);
    });
    return () => { live = false; observer.disconnect(); chart?.dispose(); };
  }, [days, language, en]);

  return <div className="district-weather-graph" role="img" aria-label={en ? "Seven-day chart of high and low temperatures and daytime chance of rain" : "Grafik tujuh hari suhu maksimum, minimum, dan peluang hujan siang"} ref={host}/>;
}
