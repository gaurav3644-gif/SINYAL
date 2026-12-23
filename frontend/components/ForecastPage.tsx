"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Activity, MapPinned } from "lucide-react";
import ProtectedPage from "./ProtectedPage";
import IndonesiaMap from "./IndonesiaMap";
import TimeChart, { type ChartBand, type ChartLine } from "./TimeChart";
import { useAgentPageContext } from "./AgentContext";
import type { FeatureCollection, FrontendState, NationalPanel } from "@/lib/types";
import { formatWeek, formatWeeksInText } from "@/lib/week";

type ProvinceData = { code: string; tren: { x: string[]; nama: string; seri: Record<string, (number | null)[]> }; prakiraan: Record<string, { x: string[]; median: (number | null)[]; b80: (number | null)[]; a80: (number | null)[] }> };
type HindcastData = { x: string[]; y: (number | null)[]; median: (number | null)[]; b80: (number | null)[]; a80: (number | null)[]; model: string; lolos: boolean; dua_tahun: Record<string, string | number>; semua: Record<string, string | number> };

function nationalLines(panel: NationalPanel): { dates: string[]; lines: ChartLine[]; bands: ChartBand[] } {
  const dates = [...new Set([...panel.x, ...(panel.prakiraan_ili?.x || []), ...(panel.prakiraan?.x || [])])].sort();
  function values(xs: string[], ys: (number | null)[]) { const map = new Map(xs.map((x, i) => [x, ys[i]])); return dates.map(date => map.get(date) ?? null); }
  const lines: ChartLine[] = [
    { name: "ILI · FluID", values: values(panel.x, panel.ili), color: "#187b58", area: true },
    { name: "SARI · FluID", values: values(panel.x, panel.sari), color: "#c35d28" },
  ];
  if (panel.prakiraan_ili) lines.push({ name: "Forecast ILI", values: values(panel.prakiraan_ili.x, panel.prakiraan_ili.median), color: "#159447", dashed: true });
  if (panel.prakiraan) lines.push({ name: "Forecast SARI", values: values(panel.prakiraan.x, panel.prakiraan.median), color: "#e77712", dashed: true });
  const bands: ChartBand[] = [];
  if (panel.prakiraan_ili) bands.push({ name: "ILI 80%", lower: values(panel.prakiraan_ili.x, panel.prakiraan_ili.b80), upper: values(panel.prakiraan_ili.x, panel.prakiraan_ili.a80), color: "#159447", opacity: 0.16 });
  if (panel.prakiraan) bands.push({ name: "SARI 80%", lower: values(panel.prakiraan.x, panel.prakiraan.b80), upper: values(panel.prakiraan.x, panel.prakiraan.a80), color: "#e77712", opacity: 0.16 });
  return { dates, lines, bands };
}

function ForecastContent({ state }: { state: FrontendState }) {
  const { setPageContext } = useAgentPageContext();
  const en = state.language === "en";
  const [geo, setGeo] = useState<FeatureCollection | null>(null);
  const [selected, setSelected] = useState("");
  const [regional, setRegional] = useState<ProvinceData | null>(null);
  const [loading, setLoading] = useState(false);
  const [target, setTarget] = useState("nasional_ili");
  const [horizon, setHorizon] = useState(1);
  const [hindcast, setHindcast] = useState<HindcastData | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { setPageContext({ page: "forecast", province: selected }); }, [setPageContext, selected]);
  const provinces = useMemo(() => state.provinces || [], [state.provinces]);
  const available = useMemo(() => provinces.map(p => p.code), [provinces]);
  useEffect(() => {
    const requested = new URLSearchParams(window.location.search).get("provinsi");
    if (requested && available.includes(requested)) setSelected(requested);
  }, [available]);
  useEffect(() => {
    const url = new URL(window.location.href);
    if (selected) url.searchParams.set("provinsi", selected);
    else url.searchParams.delete("provinsi");
    window.history.replaceState(null, "", url);
  }, [selected]);
  useEffect(() => {
    fetch("/peta/geo/", { credentials: "include" }).then(r => r.json()).then(setGeo).catch(() => setError(en ? "Map unavailable. Select a province from the list." : "Peta tidak tersedia. Pilih provinsi dari daftar."));
  }, [en]);
  useEffect(() => {
    if (!selected) { setRegional(null); return; }
    const controller = new AbortController(); setLoading(true); setError("");
    fetch(`/prakiraan/provinsi/${encodeURIComponent(selected)}/`, { credentials: "include", signal: controller.signal })
      .then(r => { if (!r.ok) throw Error(); return r.json(); }).then(data => { setRegional(data); setLoading(false); })
      .catch(e => { if (e.name !== "AbortError") { setLoading(false); setError(en ? "Province data could not be loaded." : "Data provinsi tidak dapat dimuat."); } });
    return () => controller.abort();
  }, [selected, en]);
  useEffect(() => {
    if (selected || !state.national) return;
    const controller = new AbortController();
    fetch(`/prakiraan/uji/?sasaran=${target}&h=${horizon}`, { credentials: "include", signal: controller.signal })
      .then(r => { if (!r.ok) throw Error(); return r.json(); }).then(setHindcast).catch(() => setHindcast(null));
    return () => controller.abort();
  }, [selected, state.national, target, horizon]);
  const national = state.national;
  const nationalChart = useMemo(() => national ? nationalLines(national) : null, [national]);
  const province = provinces.find(p => p.code === selected);
  const regionLines = useMemo(() => {
    if (!regional) return null;
    const xs = regional.tren.x;
    const forecasts = regional.prakiraan || {};
    const dates = [...new Set([...xs, ...Object.values(forecasts).flatMap(f => f.x)])].sort();
    const values = (origin: string[], series: (number | null)[]) => { const m = new Map(origin.map((x, i) => [x, series[i]])); return dates.map(x => m.get(x) ?? null); };
    const lines: ChartLine[] = [
      { name: "ILI · SKDR", values: values(xs, regional.tren.seri.skdr_ili || []), color: "#187b58" },
      { name: "Pneumonia · SKDR", values: values(xs, regional.tren.seri.skdr_pneumonia || []), color: "#c35d28" },
    ];
    if (forecasts.skdr_ili) lines.push({ name: "Forecast ILI", values: values(forecasts.skdr_ili.x, forecasts.skdr_ili.median), color: "#159447", dashed: true });
    if (forecasts.skdr_pneumonia) lines.push({ name: "Forecast pneumonia", values: values(forecasts.skdr_pneumonia.x, forecasts.skdr_pneumonia.median), color: "#e77712", dashed: true });
    const bands: ChartBand[] = Object.entries(forecasts).map(([key, forecast]) => ({
      name: `${key} 80%`, lower: values(forecast.x, forecast.b80), upper: values(forecast.x, forecast.a80),
      color: key === "skdr_ili" ? "#159447" : "#e77712", opacity: 0.16,
    }));
    return { dates, lines, bands, count: Object.keys(forecasts).length };
  }, [regional]);
  return <>
    <div className="page-banner forecast-banner"><span className="banner-icon"><Activity/></span><div><small>{en ? "EVALUATED PROJECTIONS" : "PROYEKSI TEREVALUASI"}</small><h1>{en ? "Forecast" : "Prakiraan"}</h1></div></div>
    <div className="tab-row"><Link href="/peta/">{en ? "Map" : "Peta"}</Link><Link className="selected" href="/prakiraan/">{en ? "Forecast" : "Prakiraan"}<span className="experimental">{en ? "Experimental" : "Eksperimental"}</span></Link></div>
    <p className="intro-text">{en ? "Forecasts estimate possible outcomes for coming weeks. They are separate from sector signals and appear only when the model passes evaluation." : "Prakiraan memperkirakan kemungkinan beberapa minggu ke depan. Prakiraan terpisah dari sinyal sektor dan hanya tampil bila model lolos evaluasi."}</p>
    <section className="card province-picker"><div className="card-heading"><div><h2>{en ? "Explore forecasts by region" : "Jelajahi prakiraan menurut wilayah"}</h2><p>{en ? "Click a province on the map, or choose it from the list." : "Klik provinsi pada peta atau pilih dari daftar."}</p></div><div className="province-actions"><button className="button button-light" onClick={() => setSelected("")}>{en ? "All Indonesia" : "Seluruh Indonesia"}</button><label>{en ? "Province" : "Provinsi"}<select value={selected} onChange={e => setSelected(e.target.value)}><option value="">{en ? "Choose a province" : "Pilih provinsi"}</option>{provinces.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}</select></label></div></div>
      <div className="province-map"><IndonesiaMap geo={geo} provinceMode availableProvinces={available} selected={selected} onSelect={code => { if (available.includes(code)) setSelected(code); }}/></div>
      <p className="muted small">{en ? "Map outlines show districts and cities. Selecting one opens its province." : "Batas peta menunjukkan kabupaten dan kota. Memilih salah satunya membuka provinsinya."}</p></section>
    {error && <p role="alert" className="error-message">{error}</p>}
    {selected ? <section className="card"><h2><MapPinned size={21}/>{province?.name || selected}</h2>{loading ? <p>{en ? "Loading province data…" : "Memuat data provinsi…"}</p> : regionLines ? <><p className="muted">{regionLines.count ? en ? "Evaluated regional forecast available." : "Prakiraan wilayah yang lolos evaluasi tersedia." : en ? "No regional forecast has passed evaluation. The chart shows observations only." : "Belum ada prakiraan wilayah yang lolos evaluasi. Grafik hanya menampilkan data amatan."}</p><TimeChart dates={regionLines.dates} lines={regionLines.lines} bands={regionLines.bands}/><p className="small muted">{en ? "Province-level SKDR data; separate from national WHO FluID forecasts." : "Data SKDR tingkat provinsi; terpisah dari prakiraan nasional WHO FluID."}</p></> : null}</section>
      : <><section className="card"><h2>{en ? "National ILI and SARI forecasts" : "Prakiraan ILI dan SARI nasional"}</h2>{nationalChart ? <><TimeChart dates={nationalChart.dates} lines={nationalChart.lines} bands={nationalChart.bands}/>{national?.prakiraan_list?.map(f => <p className="small muted" key={f.target}><span className="experimental">{en ? "Experimental" : "Eksperimental"}</span> {f.target}: {f.nama} · {f.horizon.join(", ")} {en ? "weeks after" : "minggu setelah"} {formatWeek(f.batas, state.language)}</p>)}{!national?.prakiraan_list?.length && <p>{en ? "No model has passed evaluation for the latest data." : "Belum ada model yang lolos evaluasi untuk data terbaru."}</p>}</> : <p>{en ? "No national series is available in this data mode." : "Seri nasional tidak tersedia dalam mode data ini."}</p>}</section>
      {national && <section className="card"><h2>{en ? "Forecasts vs. observations" : "Prakiraan vs. amatan"}</h2><p className="muted">{en ? "Retrospective test: compare what the model would have predicted with the observed weekly cases." : "Uji retrospektif: bandingkan prakiraan model dengan kasus mingguan yang diamati."}</p><div className="filter-row"><label>{en ? "Target" : "Sasaran"}<select value={target} onChange={e => setTarget(e.target.value)}><option value="nasional_ili">{en ? "National ILI" : "ILI nasional"}</option><option value="nasional_sari">{en ? "National SARI" : "SARI nasional"}</option></select></label><label>{en ? "Weeks ahead" : "Minggu ke depan"}<select value={horizon} onChange={e => setHorizon(Number(e.target.value))}>{[1,2,3,4,12,26].map(h => <option value={h} key={h}>{h}</option>)}</select></label></div>{hindcast && <><p className="small">{en ? "Model" : "Model"}: {hindcast.model} · {hindcast.lolos ? en ? "Passed evaluation" : "Lolos evaluasi" : en ? "Evaluation only" : "Hanya evaluasi"}</p><TimeChart dates={hindcast.x} lines={[{ name: en ? "Observed" : "Amatan", values: hindcast.y, color: "#183455" }, { name: en ? "Forecast" : "Prakiraan", values: hindcast.median, color: "#159447", dashed: true }]} bands={[{ name: "80%", lower: hindcast.b80, upper: hindcast.a80, color: "#159447", opacity: 0.14 }]}/><div className="metric-grid">{[["n", en ? "Weeks tested" : "Minggu diuji"], ["mae", en ? "Mean absolute error" : "Rata-rata galat"], ["cakupan80", en ? "80% interval coverage" : "Cakupan interval 80%"]].map(([key, label]) => <div key={key}><span>{label}</span><strong>{hindcast.dua_tahun?.[key] ?? "—"}</strong></div>)}</div></>}</section>}
      {!!national?.sumber?.length && <section className="card"><h2>{en ? "Data sources" : "Sumber data"}</h2><ul className="source-list">{national.sumber.map((source, i) => <li key={i}>{formatWeeksInText(source.sitasi, state.language)}{source.data_terakhir && <> · {en ? "latest data" : "data terakhir"} {formatWeek(source.data_terakhir, state.language)}</>}</li>)}</ul></section>}</>}
    <section className="card note-card"><h2>{en ? "How to read forecasts" : "Cara membaca prakiraan"}</h2><p>{en ? "Dashed lines are forecasts. Regional forecasts use SKDR observations; national forecasts use WHO FluID. Forecasts do not trigger sector signals or notifications. These experimental results await expert review." : "Garis putus-putus adalah prakiraan. Prakiraan wilayah memakai amatan SKDR; prakiraan nasional memakai WHO FluID. Prakiraan tidak memicu sinyal sektor atau notifikasi. Hasil eksperimental ini menunggu tinjauan pakar."}</p><a className="text-link" href="/tentang/">{en ? "Methods and limitations" : "Metode dan keterbatasan"} →</a></section>
  </>;
}

export default function ForecastPage() { return <ProtectedPage page="forecast">{state => <ForecastContent state={state}/>}</ProtectedPage>; }
