"use client";

import { useEffect, useState } from "react";
import type { Language } from "@/lib/types";
import WeatherChart, { type WeatherDay, weatherDayLabel } from "./WeatherChart";

type Forecast = { district: string; days: WeatherDay[] };

export default function DistrictWeatherForecast({ code, name, language }: { code?: string; name?: string; language: Language }) {
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const en = language === "en";

  useEffect(() => {
    setForecast(null);
    setError("");
    if (!code) { setLoading(false); return; }
    const controller = new AbortController();
    setLoading(true);
    const params = new URLSearchParams({ kode: code, language });
    fetch(`/frontend/weather-forecast/?${params}`, { credentials: "include", cache: "no-store", signal: controller.signal })
      .then(async response => {
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "unavailable");
        return result as Forecast;
      })
      .then(result => { setForecast(result); setLoading(false); })
      .catch(reason => {
        if (reason.name === "AbortError") return;
        setError(reason.message === "not_configured" ? "not_configured" : "unavailable");
        setLoading(false);
      });
    return () => controller.abort();
  }, [code, language]);

  if (!code) return null;

  return <section className="card district-weather" aria-busy={loading}>
    <div className="district-weather-heading"><div><small className="district-weather-brand"><img src="https://www.google.com/images/branding/googleg/1x/googleg_standard_color_128dp.png" alt="" aria-hidden="true" width="18" height="18"/>{en ? "GOOGLE WEATHER" : "CUACA GOOGLE"}</small><h2>{en ? "Next 7 days" : "7 hari ke depan"} · {name || forecast?.district}</h2></div><span>{en ? "Weather forecast" : "Prakiraan cuaca"}</span></div>
    <p className="muted">{en ? "Weather at one representative point in this district, starting today. It may differ elsewhere in the district. This does not change SINYAL's health signals or the selected map week." : "Cuaca di satu titik perwakilan wilayah ini, mulai hari ini. Cuaca di bagian lain wilayah dapat berbeda. Data ini tidak mengubah sinyal kesehatan SINYAL atau minggu peta yang dipilih."}</p>
    {loading ? <p className="muted" role="status">{en ? "Loading weather forecast…" : "Memuat prakiraan cuaca…"}</p> : error ? <p className="muted" role="status">{error === "not_configured" ? en ? "Weather forecast is not configured yet." : "Prakiraan cuaca belum dikonfigurasi." : en ? "Weather forecast is temporarily unavailable." : "Prakiraan cuaca sementara tidak tersedia."}</p> : forecast ? <>
      <div className="district-weather-visual"><div className="district-weather-visual-inner"><WeatherChart days={forecast.days} language={language}/>
      <div className="district-weather-conditions">{forecast.days.map(day => <div key={day.date}><strong>{weatherDayLabel(day.date, language)}</strong><span>{day.condition || (en ? "Conditions unavailable" : "Kondisi tidak tersedia")}</span></div>)}</div></div></div>
      <details className="district-weather-details"><summary>{en ? "View daily values" : "Lihat nilai harian"}</summary><div className="district-weather-table-wrap"><table><thead><tr><th>{en ? "Date" : "Tanggal"}</th><th>{en ? "High" : "Maks"}</th><th>{en ? "Low" : "Min"}</th><th>{en ? "Daytime rain chance" : "Peluang hujan siang"}</th></tr></thead><tbody>{forecast.days.map(day => <tr key={day.date}><td>{weatherDayLabel(day.date, language)}</td><td>{day.high_c == null ? "—" : `${Math.round(day.high_c)}°C`}</td><td>{day.low_c == null ? "—" : `${Math.round(day.low_c)}°C`}</td><td>{day.rain_chance_pct == null ? "—" : `${day.rain_chance_pct}%`}</td></tr>)}</tbody></table></div></details>
    </> : null}
    {forecast && <p className="district-weather-credit">Source: Includes weather data from Google.</p>}
  </section>;
}
