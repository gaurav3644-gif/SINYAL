"use client";

import { useEffect, useState } from "react";
import type { Language } from "@/lib/types";

type ForecastDay = { date: string; condition: string | null; high_c: number | null; low_c: number | null; rain_chance_pct: number | null };
type Forecast = { district: string; days: ForecastDay[] };

function dayLabel(value: string, language: Language) {
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat(language === "en" ? "en-GB" : "id-ID", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(Date.UTC(year, month - 1, day)));
}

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
    {loading ? <p className="muted" role="status">{en ? "Loading weather forecast…" : "Memuat prakiraan cuaca…"}</p> : error ? <p className="muted" role="status">{error === "not_configured" ? en ? "Weather forecast is not configured yet." : "Prakiraan cuaca belum dikonfigurasi." : en ? "Weather forecast is temporarily unavailable." : "Prakiraan cuaca sementara tidak tersedia."}</p> : forecast ? <div className="district-weather-days">{forecast.days.map(day => <div className="district-weather-day" key={day.date}>
      <strong>{dayLabel(day.date, language)}</strong>
      <span>{day.condition || (en ? "Conditions unavailable" : "Kondisi tidak tersedia")}</span>
      <b>{day.high_c == null ? "—" : `${Math.round(day.high_c)}°`} <small>/ {day.low_c == null ? "—" : `${Math.round(day.low_c)}°C`}</small></b>
      <small>{en ? "Daytime rain chance" : "Peluang hujan siang"}: {day.rain_chance_pct == null ? "—" : `${day.rain_chance_pct}%`}</small>
    </div>)}</div> : null}
    {forecast && <p className="district-weather-credit">Source: Includes weather data from Google.</p>}
  </section>;
}
