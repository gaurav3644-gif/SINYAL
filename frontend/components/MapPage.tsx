"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { CalendarDays, ChevronLeft, ChevronRight, MapPinned } from "lucide-react";
import ProtectedPage from "./ProtectedPage";
import IndonesiaMap from "./IndonesiaMap";
import TimeChart, { type ChartLine } from "./TimeChart";
import MapInsights from "./MapInsights";
import DistrictWeatherForecast from "./DistrictWeatherForecast";
import MapLayerPicker from "./MapLayerPicker";
import SignalDistrictDialog, { type ScoredDistrict } from "./SignalDistrictDialog";
import { useAgentPageContext } from "./AgentContext";
import type { FeatureCollection, FrontendState, MapData, MapInsights as Insights, MapLayers, MapOverlayKind } from "@/lib/types";
import { formatWeek, formatWeeksInText } from "@/lib/week";

function monday(key: string) {
  const [year, week] = key.split("-W").map(Number);
  const date = new Date(Date.UTC(year, 0, 4));
  date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7 + (week - 1) * 7);
  return date.toISOString().slice(0, 10);
}
function sunday(key: string) {
  const date = new Date(`${monday(key)}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + 6);
  return date.toISOString().slice(0, 10);
}
function isoWeek(value: string) {
  const date = new Date(`${value}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + 4 - (date.getUTCDay() || 7));
  const year = date.getUTCFullYear();
  const start = new Date(Date.UTC(year, 0, 1));
  return `${year}-W${String(Math.ceil(((date.getTime() - start.getTime()) / 86400000 + 1) / 7)).padStart(2, "0")}`;
}

function MapContent({ state }: { state: FrontendState }) {
  const { setPageContext } = useAgentPageContext();
  const en = state.language === "en";
  const weeks = useMemo(() => state.weeks || [], [state.weeks]);
  const [index, setIndex] = useState(Math.max(0, weeks.length - 1));
  const [dateInput, setDateInput] = useState(weeks.length ? monday(weeks[weeks.length - 1]) : "");
  const [geo, setGeo] = useState<FeatureCollection | null>(null);
  const [data, setData] = useState<MapData | null>(null);
  const [insights, setInsights] = useState<Insights | null>(null);
  const [layers, setLayers] = useState<MapLayers | null>(null);
  const [overlayKind, setOverlayKind] = useState<MapOverlayKind>("none");
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [selected, setSelected] = useState<string>();
  const [categoryScore, setCategoryScore] = useState<1 | 2 | 3 | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { setPageContext({ page: "map", district: selected, week: weeks[index] }); }, [setPageContext, selected, weeks, index]);
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const year = params.get("tahun"), week = Number(params.get("minggu"));
    const requested = year && week ? `${year}-W${String(week).padStart(2, "0")}` : "";
    const match = weeks.indexOf(requested);
    if (match >= 0) { setIndex(match); setDateInput(monday(weeks[match])); }
  }, [weeks]);
  useEffect(() => {
    fetch("/peta/geo/", { credentials: "include", cache: "no-store" }).then(r => { if (!r.ok) throw Error(); return r.json(); })
      .then(value => { if (!Array.isArray(value.features) || !value.features.length) throw Error(); setGeo(value); })
      .catch(() => setError(en ? "District boundaries are missing. Ask an administrator to reload the region data." : "Batas kabupaten/kota belum tersedia. Minta administrator memuat ulang data wilayah."));
  }, [en]);
  useEffect(() => {
    if (!weeks.length) return;
    const controller = new AbortController();
    const [year, week] = weeks[index].split("-W");
    fetch(`/peta/data/?tahun=${year}&minggu=${Number(week)}`, { credentials: "include", signal: controller.signal })
      .then(r => { if (!r.ok) throw Error(); return r.json(); }).then(setData)
      .catch(e => { if (e.name !== "AbortError") setError(en ? "Weekly data could not be loaded." : "Data mingguan tidak dapat dimuat."); });
    return () => controller.abort();
  }, [weeks, index, en]);
  useEffect(() => {
    if (!weeks.length) return;
    const controller = new AbortController();
    const [year, week] = weeks[index].split("-W");
    const params = new URLSearchParams({ tahun: year, minggu: String(Number(week)) });
    if (selected) params.set("kode", selected);
    setInsightsLoading(true);
    fetch(`/frontend/map-insights/?${params}`, { credentials: "include", signal: controller.signal })
      .then(r => { if (!r.ok) throw Error(); return r.json(); })
      .then(value => { setInsights(value); setInsightsLoading(false); })
      .catch(e => { if (e.name !== "AbortError") { setInsights(null); setInsightsLoading(false); } });
    return () => controller.abort();
  }, [weeks, index, selected]);
  useEffect(() => {
    if (!weeks.length) return;
    const controller = new AbortController();
    const [year, week] = weeks[index].split("-W");
    setLayers(null);
    fetch(`/frontend/map-layers/?tahun=${year}&minggu=${Number(week)}`, { credentials: "include", signal: controller.signal })
      .then(r => { if (!r.ok) throw Error(); return r.json(); }).then(setLayers)
      .catch(e => { if (e.name !== "AbortError") setLayers(null); });
    return () => controller.abort();
  }, [weeks, index]);
  function selectIndex(next: number) { setIndex(next); setDateInput(monday(weeks[next])); setError(""); }
  function changeDate(value: string) {
    setDateInput(value);
    const next = weeks.indexOf(isoWeek(value));
    if (next < 0) { setError(en ? "No data for this week. Choose a date in the available range." : "Tidak ada data untuk minggu ini. Pilih tanggal dalam rentang tersedia."); return; }
    setError(""); setIndex(next);
  }
  const currentData = data?.minggu === weeks[index] ? data : null;
  const feature = geo?.features.find(f => f.properties.kode === selected);
  const property = selected ? currentData?.props[selected] : undefined;
  const counts = currentData?.ringkas || {};
  const scoreLabels = en ? {
    3: "priority districts or cities", 2: "districts or cities to review", 1: "districts or cities with one active sector",
  } : {
    3: "kabupaten atau kota prioritas", 2: "kabupaten atau kota perlu ditinjau", 1: "kabupaten atau kota dengan satu sektor aktif",
  };
  const categoryDistricts = useMemo<ScoredDistrict[]>(() => {
    if (!currentData || categoryScore === null) return [];
    const names = new Map(geo?.features.map(item => [item.properties.kode, item.properties]));
    return Object.entries(currentData.props).filter(([, item]) => item.skor === categoryScore)
      .map(([code, item]) => ({ code, name: item.nama || names.get(code)?.nama || code,
        province: item.provinsi || names.get(code)?.provinsi || "" }))
      .sort((a, b) => a.province.localeCompare(b.province, "id") || a.name.localeCompare(b.name, "id"));
  }, [currentData, categoryScore, geo]);
  const national = state.national;
  const trendLines = useMemo<ChartLine[]>(() => national ? [
    { name: "ILI · FluID", values: national.ili, color: "#187b58", area: true },
    { name: "SARI · FluID", values: national.sari, color: "#c35d28", area: true },
    { name: en ? "Influenza positivity · FluNet" : "Positivitas influenza · FluNet", values: national.flu_pos || [], color: "#008d83", dotted: true, yAxisIndex: 1 },
  ] : [], [national, en]);
  return <>
    <div className="page-banner map-banner"><span className="banner-icon"><MapPinned/></span><div><small>{en ? "ONE HEALTH SURVEILLANCE" : "SURVEILANS ONE HEALTH"}</small><h1>{en ? "Signal map" : "Peta sinyal"}</h1></div></div>
    <p className="intro-text">{en ? "Each district or city shows how many sectors have signals in the selected ISO week. Choose any date to view its Monday–Sunday week." : "Tiap kabupaten atau kota menunjukkan jumlah sektor bersinyal pada minggu ISO yang dipilih. Pilih tanggal untuk melihat minggu Senin–Minggu yang memuatnya."}</p>
    <section className="week-bar"><label htmlFor="map-date"><CalendarDays size={18}/>{en ? "Select a date" : "Pilih tanggal"}</label>
      <button aria-label={en ? "Previous week" : "Minggu sebelumnya"} disabled={index === 0 || !weeks.length} onClick={() => selectIndex(index - 1)}><ChevronLeft/></button>
      <input id="map-date" type="date" value={dateInput} min={weeks.length ? monday(weeks[0]) : undefined} max={weeks.length ? sunday(weeks[weeks.length - 1]) : undefined} onChange={e => changeDate(e.target.value)}/>
      <button aria-label={en ? "Next week" : "Minggu berikutnya"} disabled={index >= weeks.length - 1} onClick={() => selectIndex(index + 1)}><ChevronRight/></button>
      <strong>{formatWeek(currentData?.minggu || (weeks.length ? weeks[index] : undefined), state.language)}</strong></section>
    {error && <p role="alert" className="error-message">{error}</p>}
    <MapLayerPicker layers={layers} kind={overlayKind} onChange={setOverlayKind} selected={selected} language={state.language}/>
    <div className="map-layout"><section className="map-card"><IndonesiaMap geo={geo} signals={currentData?.props} selected={selected} overlay={layers} overlayKind={overlayKind} onSelect={setSelected}/>
      <div className="map-legend"><b>{en ? "Sectors with signals" : "Sektor bersinyal"}</b>{[["#e5edf8", en ? "0 active" : "0 aktif"], ["#ffe680", en ? "1 sector" : "1 sektor"], ["#ff9b3d", en ? "2 review" : "2 tinjau"], ["#e11d48", en ? "3 priority" : "3 prioritas"]].map(([color, label]) => <span key={color}><i style={{ background: color }}/>{label}</span>)}</div>
    </section><aside className="map-side"><section className="card"><h2>{formatWeek(currentData?.minggu || weeks[index], state.language)}{currentData?.kualitas?.sementara && <span className="experimental">{en ? "Provisional" : "Sementara"}</span>}</h2>
      {([3, 2, 1] as const).map(score => <button className="count-row count-row-button" type="button" key={score} disabled={!currentData} onClick={() => setCategoryScore(score)} aria-label={`${en ? "Show" : "Lihat"} ${counts[String(score)] || 0} ${scoreLabels[score]}`}><i className={`dot dot-${score}`}/><strong>{currentData ? counts[String(score)] || 0 : "—"}</strong><span>{scoreLabels[score]}</span><ChevronRight className="count-chevron" size={17} aria-hidden="true"/></button>)}
      </section><section className="card"><h2>{en ? "Needs attention" : "Perlu perhatian"}</h2><p>{!currentData ? en ? "Loading this week's signals…" : "Memuat sinyal minggu ini…" : (counts["2"] || 0) + (counts["3"] || 0) ? en ? "Review the highlighted districts on the map." : "Tinjau wilayah yang ditandai pada peta." : en ? "No district or city has signals in two or more sectors this week." : "Tidak ada kabupaten atau kota dengan sinyal di dua sektor atau lebih minggu ini."}</p></section>
      <section className="card"><h2>{feature?.properties.nama || (en ? "Select a district" : "Pilih kabupaten/kota")}</h2>{feature ? <><p className="muted">{feature.properties.provinsi} · {feature.properties.kode}</p><p className="score-band">{property?.skor ?? "—"} {en ? "active sectors" : "sektor aktif"}</p><div className="signal-tags"><span>{property?.manusia ? "●" : "○"} {en ? "Human" : "Manusia"}</span><span>{property?.hewan ? "●" : "○"} {en ? "Animal" : "Hewan"}</span><span>{property?.lingkungan ? "●" : "○"} {en ? "Environment" : "Lingkungan"}</span></div><a className="text-link" href={`/wilayah/${feature.properties.kode}/`}>{en ? "View district detail" : "Lihat detail wilayah"} →</a></> : <p>{en ? "Click a district or city on the map to inspect its signals." : "Klik kabupaten atau kota pada peta untuk melihat sinyalnya."}</p>}</section></aside></div>
    <SignalDistrictDialog score={categoryScore} title={categoryScore ? scoreLabels[categoryScore] : ""} week={formatWeek(currentData?.minggu || weeks[index], state.language)} districts={categoryDistricts} language={state.language} onSelect={setSelected} onClose={() => setCategoryScore(null)}/>
    <DistrictWeatherForecast code={selected} name={feature?.properties.nama} language={state.language}/>
    <div className="map-insights"><MapInsights data={insights} selected={selected} language={state.language} loading={insightsLoading}/></div>
    {national && <section className="card national-trends" style={{ marginTop: 22 }}><h2>{en ? "National ILI, SARI and influenza trends" : "Tren ILI, SARI, dan influenza nasional"}</h2>
      <p className="muted">{en ? "Observed national history from WHO FluID and FluNet. This context does not change with the selected map week or district." : "Riwayat amatan nasional dari WHO FluID dan FluNet. Konteks ini tidak berubah mengikuti minggu atau kabupaten/kota yang dipilih pada peta."}</p>
      <TimeChart dates={national.x} lines={trendLines} primaryAxisName={en ? "Cases / week" : "Kasus / minggu"} secondaryAxisName={en ? "Positive (%)" : "Positif (%)"} language={state.language} controls height={390}/>
      <p className="small muted">{en ? "Latest influenza positivity" : "Positivitas influenza terakhir"}: {national.pos_terakhir == null ? "—" : `${national.pos_terakhir}%`}{national.terakhir?.flunet ? ` · FluNet ${formatWeek(national.terakhir.flunet, state.language)}` : ""}{national.terakhir?.fluid ? ` · FluID ${formatWeek(national.terakhir.fluid, state.language)}` : ""}. <Link className="text-link" href="/prakiraan/">{en ? "Explore forecasts" : "Lihat prakiraan"} →</Link></p>
    </section>}
    {currentData?.kualitas?.pesan?.length ? <details className="card note-card" style={{ marginTop: 22 }}><summary>{en ? "Data quality notes" : "Catatan kualitas data"} ({currentData.kualitas.pesan.length})</summary><ul>{currentData.kualitas.pesan.map((message, i) => <li key={i}>{formatWeeksInText(message, state.language)}</li>)}</ul></details> : null}
  </>;
}

export default function MapPage() { return <ProtectedPage page="map">{state => <MapContent state={state}/>}</ProtectedPage>; }
