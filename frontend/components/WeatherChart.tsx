"use client";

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

const WIDTH = 840;
const HEIGHT = 290;
const LEFT = 48;
const RIGHT = 48;
const TOP = 52;
const BOTTOM = 40;
const PLOT_HEIGHT = HEIGHT - TOP - BOTTOM;
const PLOT_WIDTH = WIDTH - LEFT - RIGHT;

export default function WeatherChart({ days, language }: { days: WeatherDay[]; language: Language }) {
  const en = language === "en";
  const temperatures = days.flatMap(day => [day.high_c, day.low_c]).filter((value): value is number => value !== null && Number.isFinite(value));
  const min = temperatures.length ? Math.floor(Math.min(...temperatures) - 2) : 0;
  const max = temperatures.length ? Math.ceil(Math.max(...temperatures) + 2) : 40;
  const range = Math.max(1, max - min);
  const x = (index: number) => LEFT + PLOT_WIDTH * (index + 0.5) / days.length;
  const temperatureY = (value: number) => TOP + PLOT_HEIGHT * (max - value) / range;
  const rainY = (value: number) => TOP + PLOT_HEIGHT * (1 - Math.min(100, Math.max(0, value)) / 100);

  function temperatureLine(field: "high_c" | "low_c", color: string) {
    return <g stroke={color} fill={color}>
      {days.slice(1).map((day, index) => {
        const previous = days[index][field];
        const current = day[field];
        return previous == null || current == null ? null :
          <line key={day.date} x1={x(index)} y1={temperatureY(previous)} x2={x(index + 1)} y2={temperatureY(current)} strokeWidth="2.5" vectorEffect="non-scaling-stroke"/>;
      })}
      {days.map((day, index) => day[field] == null ? null :
        <circle key={day.date} cx={x(index)} cy={temperatureY(day[field])} r="3.5" stroke="white" strokeWidth="1.5" vectorEffect="non-scaling-stroke"><title>{weatherDayLabel(day.date, language)}: {day[field]}°C</title></circle>)}
    </g>;
  }

  return <svg className="district-weather-graph" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={en ? "Seven-day chart of high and low temperatures and daytime chance of rain" : "Grafik tujuh hari suhu maksimum, minimum, dan peluang hujan siang"}>
    <g className="district-weather-chart-legend">
      <line x1="48" y1="17" x2="69" y2="17" stroke="#bb5b36" strokeWidth="2.5"/><text x="75" y="21">{en ? "High °C" : "Maks °C"}</text>
      <line x1="178" y1="17" x2="199" y2="17" stroke="#485c71" strokeWidth="2.5"/><text x="205" y="21">{en ? "Low °C" : "Min °C"}</text>
      <rect x="304" y="11" width="15" height="12" fill="#92bbce"/><text x="326" y="21">{en ? "Daytime rain chance %" : "Peluang hujan siang %"}</text>
    </g>
    {[0, 1, 2, 3].map(index => {
      const value = min + range * (3 - index) / 3;
      const y = TOP + PLOT_HEIGHT * index / 3;
      return <g key={index}><line x1={LEFT} x2={WIDTH - RIGHT} y1={y} y2={y} stroke="#e9eff0" strokeDasharray="3 3"/>
        <text x={LEFT - 8} y={y + 4} textAnchor="end" className="district-weather-axis">{Math.round(value)}°</text>
        <text x={WIDTH - RIGHT + 8} y={y + 4} textAnchor="start" className="district-weather-axis">{Math.round((3 - index) * 100 / 3)}%</text></g>;
    })}
    {days.map((day, index) => day.rain_chance_pct == null ? null : <rect key={day.date} x={x(index) - 12} y={rainY(day.rain_chance_pct)} width="24" height={TOP + PLOT_HEIGHT - rainY(day.rain_chance_pct)} fill="#92bbce" opacity=".8"><title>{weatherDayLabel(day.date, language)}: {day.rain_chance_pct}%</title></rect>)}
    {temperatureLine("high_c", "#bb5b36")}
    {temperatureLine("low_c", "#485c71")}
    <line x1={LEFT} x2={WIDTH - RIGHT} y1={TOP + PLOT_HEIGHT} y2={TOP + PLOT_HEIGHT} stroke="#cbd3d5"/>
    {days.map((day, index) => <text key={day.date} x={x(index)} y={HEIGHT - 15} textAnchor="middle" className="district-weather-axis">{weatherDayLabel(day.date, language)}</text>)}
  </svg>;
}
