"use client";

import type { Language, MapLayers, MapOverlayKind } from "@/lib/types";
import { formatWeek } from "@/lib/week";

const OPTIONS: { key: MapOverlayKind; en: string; id: string }[] = [
  { key: "none", en: "Signals only", id: "Hanya sinyal" },
  { key: "fire", en: "Fire detections", id: "Deteksi api" },
  { key: "rainfall", en: "Rainfall", id: "Curah hujan" },
  { key: "population", en: "Population", id: "Penduduk" },
];

export default function MapLayerPicker({ layers, kind, onChange, selected, language }: {
  layers: MapLayers | null; kind: MapOverlayKind; onChange: (kind: MapOverlayKind) => void;
  selected?: string; language: Language;
}) {
  const en = language === "en";
  const active = kind === "none" ? null : layers?.layers[kind];
  const point = selected && active?.available ? active.points[selected] : null;
  return <section className="map-layer-panel" aria-label={en ? "Hazard and exposure layers" : "Lapisan bahaya dan paparan"}>
    <div className="layer-head"><div><small>{en ? "CONTEXT OVERLAYS" : "LAPISAN KONTEKS"}</small><h2>{en ? "Hazards and exposure" : "Bahaya dan paparan"}</h2></div><span>{en ? "Does not change the signal score" : "Tidak mengubah skor sinyal"}</span></div>
    <div className="layer-options" role="group" aria-label={en ? "Choose map overlay" : "Pilih lapisan peta"}>{OPTIONS.map(option => {
      const available = option.key === "none" || Boolean(layers?.layers[option.key]?.available);
      return <button key={option.key} type="button" aria-pressed={kind === option.key} disabled={!available} onClick={() => onChange(option.key)}>
        <i className={`layer-swatch layer-${option.key}`}/>{en ? option.en : option.id}{!available && <small>{en ? "Unavailable" : "Tidak tersedia"}</small>}
      </button>;
    })}</div>
    {kind === "none" ? <p>{en ? "Choose a layer to place context markers over the weekly signal map. District colors continue to show sector signals." : "Pilih lapisan untuk menampilkan penanda konteks di atas peta sinyal mingguan. Warna wilayah tetap menunjukkan sinyal sektor."}</p> : <p>{active?.available ? <>{en ? "Showing" : "Menampilkan"} <strong>{en ? OPTIONS.find(o => o.key === kind)?.en : OPTIONS.find(o => o.key === kind)?.id}</strong> · {Object.keys(active.points).length} {en ? "districts with values" : "kabupaten/kota dengan nilai"} · {en ? "Period" : "Periode"} {formatWeek(active.period, language)}. {selected ? point ? <>{en ? "Selected district" : "Wilayah terpilih"}: <strong>{new Intl.NumberFormat(en ? "en" : "id").format(point.value)}{kind === "rainfall" ? " mm" : ""}</strong> ({point.source}, {formatWeek(point.period, language)}{point.estimate ? en ? ", estimate" : ", perkiraan" : ""}).</> : kind === "fire" ? en ? "Selected district: 0 detections in a retrieved week." : "Wilayah terpilih: 0 deteksi pada minggu yang sudah diambil." : en ? "No value for the selected district." : "Tidak ada nilai untuk wilayah terpilih." : ""}</> : en ? "This layer has no data for the selected week." : "Lapisan ini tidak memiliki data untuk minggu terpilih."}</p>}
    {kind === "fire" && active?.available && <p className="layer-source">NASA FIRMS VIIRS · {en ? "satellite fire detections, not confirmed fires; weekly district counts" : "deteksi api satelit, bukan kebakaran terkonfirmasi; jumlah mingguan kabupaten/kota"}</p>}
    {kind === "rainfall" && active?.available && <p className="layer-source">{en ? "Weekly rainfall in millimetres; CHIRPS preferred, Open-Meteo ERA5 fallback. Rainfall alone is not flood risk." : "Curah hujan mingguan dalam milimeter; CHIRPS diutamakan, Open-Meteo ERA5 sebagai cadangan. Hujan saja bukan risiko banjir."}</p>}
    {kind === "population" && active?.available && <p className="layer-source">{en ? "District population totals; BPS preferred, WorldPop estimate fallback. The year and source are shown for the selected district." : "Jumlah penduduk kabupaten/kota; BPS diutamakan, perkiraan WorldPop sebagai cadangan. Tahun dan sumber ditampilkan untuk wilayah terpilih."}</p>}
    <p className="layer-source">{en ? "Flood, earthquake and health-facility overlays await vetted data feeds." : "Lapisan banjir, gempa, dan fasilitas kesehatan menunggu sumber data yang telah diverifikasi."}</p>
  </section>;
}
