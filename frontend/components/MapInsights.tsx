"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import TimeChart, { type ChartLine } from "./TimeChart";
import type { Language, MapInsights as Insights } from "@/lib/types";
import { formatWeek } from "@/lib/week";

const METRICS = ["ili", "sari", "animal_deaths", "animal_positive", "rainfall", "temperature"] as const;
const COLORS = ["#167b59", "#c5652c", "#8562a6", "#a74865", "#168b92", "#756d55"];
const LABELS: Record<string, [string, string, string]> = {
  ili: ["ILI cases", "Kasus ILI", "Cases / week"],
  sari: ["SARI cases", "Kasus SARI", "Cases / week"],
  animal_deaths: ["Sudden animal deaths", "Kematian hewan mendadak", "Deaths / week"],
  animal_positive: ["Positive animal tests", "Tes hewan positif", "Positive / week"],
  rainfall: ["Rainfall", "Curah hujan", "mm / week"],
  temperature: ["Average temperature", "Suhu rata-rata", "°C"],
};
const SECTOR: Record<string, [string, string]> = { manusia: ["Human", "Manusia"], hewan: ["Animal", "Hewan"], lingkungan: ["Environment", "Lingkungan"] };
const REVIEW: Record<string, [string, string]> = { baru: ["New", "Baru"], ditinjau: ["Under review", "Ditinjau"], diteruskan: ["Escalated", "Diteruskan"], diabaikan: ["Dismissed", "Diabaikan"] };
const VERIFICATION: Record<string, [string, string]> = { belum: ["Pending", "Belum"], benar: ["Confirmed", "Benar"], tidak_benar: ["Not confirmed", "Tidak benar"] };
function formatTime(value: string | null, language: Language) {
  return value ? new Intl.DateTimeFormat(language === "en" ? "en-GB" : "id-ID", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)) : "—";
}

export default function MapInsights({ data, selected, language, loading }: { data: Insights | null; selected?: string; language: Language; loading: boolean }) {
  const en = language === "en";
  const [metric, setMetric] = useState<string>("ili");
  const region = data?.region;
  const available = METRICS.filter(key => (region?.series[key]?.length || 0) > 0);
  const activeMetric = available.includes(metric as typeof METRICS[number]) ? metric : available[0];
  const lines = useMemo<ChartLine[]>(() => (region?.series[activeMetric] || []).map((line, index) => ({
    name: line.source, values: line.values, color: COLORS[index % COLORS.length], area: index === 0,
  })), [region, activeMetric]);
  const observed = region?.observed || [];
  const evidence = region?.evidence || [];
  const timeline = region?.timeline;
  const lastSent = timeline?.notifications.at(-1);
  const lastResponse = [...(timeline?.notifications || [])].reverse().find(n => n.responded_at);
  const overdue = timeline?.notifications.filter(n => n.overdue).length || 0;

  return <>
    <section className="card insight-card" aria-busy={loading}>
      <div className="insight-heading"><div><small>{en ? "DATA HEALTH" : "KESEHATAN DATA"}</small><h2>{en ? "Freshness and reporting coverage" : "Kesegaran dan cakupan laporan"}</h2></div><span className="insight-week">{formatWeek(data?.week, language)}</span></div>
      <p className="muted">{en ? "How much of this week’s data has arrived? Each number is the count of districts that sent a report. The bar compares it with the usual count from the previous four weeks. A short bar means this week’s map may be incomplete; it is not an illness rate." : "Berapa banyak laporan minggu ini yang sudah masuk? Angka menunjukkan jumlah kabupaten/kota yang mengirim laporan. Batang membandingkannya dengan jumlah yang biasa melapor dalam empat minggu sebelumnya. Batang pendek berarti peta minggu ini mungkin belum lengkap; ini bukan persentase orang sakit."}</p>
      {data?.coverage.length ? <div className="coverage-grid">{data.coverage.map(source => <div className="coverage-item" key={source.kode}>
        <div><strong>{source.nama}</strong><span className={source.rendah ? "coverage-low" : ""}>{source.n} {en ? source.n === 1 ? "district" : "districts" : "kabupaten/kota"}</span></div>
        <div className="coverage-track"><i style={{ width: `${Math.min(100, Math.max(0, (source.pct || 0) * 100))}%` }}/></div>
        <small>{source.ref == null ? en ? "No recent comparison" : "Belum ada pembanding" : source.pct == null ? en ? `Usually about ${Math.round(source.ref)} districts; too few to compare reliably` : `Biasanya sekitar ${Math.round(source.ref)} kabupaten/kota; terlalu sedikit untuk perbandingan yang andal` : en ? `${Math.round(source.pct * 100)}% of usual reporting (about ${Math.round(source.ref)} districts)` : `${Math.round(source.pct * 100)}% dari laporan biasa (sekitar ${Math.round(source.ref)} kabupaten/kota)`}</small>
      </div>)}</div> : <p className="muted">{en ? "No district reporting coverage is available for this week." : "Data cakupan pelaporan kabupaten/kota tidak tersedia untuk minggu ini."}</p>}
      {region && <div className="region-freshness"><h3>{en ? `Selected district: ${region.name}` : `Wilayah terpilih: ${region.name}`}</h3>
        <p className="muted">{en ? `Weekly district reports for ${formatWeek(data?.week, language)}. “No report” means missing data, not zero cases or no risk.` : `Laporan mingguan wilayah untuk ${formatWeek(data?.week, language)}. “Tidak ada laporan” berarti data tidak tersedia, bukan nol kasus atau tanpa risiko.`}</p>
        <div className="week-report-grid">{region.week_reports.map(entry => <div className={`week-report ${entry.sources.length ? "week-report-present" : "week-report-missing"}`} key={entry.sector}>
          <strong>{SECTOR[entry.sector]?.[en ? 0 : 1] || entry.sector}</strong>
          <span>{entry.sources.length ? en ? "Report available" : "Laporan tersedia" : en ? "No weekly district report" : "Tidak ada laporan mingguan wilayah"}</span>
          {entry.sources.length > 0 && <small>{entry.sources.join(", ")}</small>}
        </div>)}</div>
        <h3 className="source-history-title">{en ? "Source history (last 52 weeks)" : "Riwayat sumber (52 minggu terakhir)"}</h3>
        {region.sources.length ? <div className="source-grid">{region.sources.map(source => <div key={`${source.sector}-${source.name}`} className="source-item"><strong>{source.name}</strong><span>{SECTOR[source.sector]?.[en ? 0 : 1] || source.sector}</span><small>{en ? "Last report" : "Laporan terakhir"}: {formatWeek(source.last_week, language)} · {source.lag_weeks} {en ? "weeks behind selected week" : "minggu sebelum minggu terpilih"}</small><small>{source.reported_weeks_8}/8 {en ? "recent weeks reported" : "minggu terakhir dilaporkan"} · {en ? "Updated" : "Diperbarui"} {formatTime(source.updated_at, language)}</small></div>)}</div> : <p className="muted">{en ? "No source rows were found for this district in the last 52 weeks." : "Tidak ada baris sumber untuk kabupaten/kota ini dalam 52 minggu terakhir."}</p>}
      </div>}
    </section>

    {!selected ? <section className="card insight-card"><h2>{en ? "Explore a district" : "Jelajahi kabupaten/kota"}</h2><p className="muted">{en ? "Select a district on the map to see its observed trends, signal evidence and response progress." : "Pilih kabupaten/kota pada peta untuk melihat tren amatan, bukti sinyal, dan perkembangan respons."}</p></section> : loading || !region || region.code !== selected ? <section className="card insight-card" aria-busy="true"><h2>{en ? "Loading district context…" : "Memuat konteks wilayah…"}</h2></section> : <>
      <section className="card insight-card"><div className="insight-heading"><div><small>{en ? "OBSERVED HISTORY" : "RIWAYAT AMATAN"}</small><h2>{region.name} · {en ? "district trends" : "tren kabupaten/kota"}</h2></div><span className="insight-week">{region.province}</span></div>
        <p className="muted">{en ? "Observed source data for the 52 weeks ending with the selected map week. Gaps mean no report; different sources are shown separately." : "Data sumber yang diamati untuk 52 minggu hingga minggu peta terpilih. Celah berarti tidak ada laporan; sumber berbeda ditampilkan terpisah."}</p>
        {available.length ? <><div className="metric-tabs" role="group" aria-label={en ? "Observed metric" : "Metrik amatan"}>{available.map(key => <button key={key} type="button" aria-pressed={activeMetric === key} onClick={() => setMetric(key)}>{LABELS[key][en ? 0 : 1]}</button>)}</div>
          <TimeChart dates={region.dates} lines={lines} primaryAxisName={activeMetric === "temperature" ? "°C" : LABELS[activeMetric][2]} height={330} language={language} controls/>
        </> : <p className="empty-insight">{en ? "No weekly observed series are available for this district in the selected period." : "Tidak ada deret amatan mingguan untuk wilayah ini pada periode terpilih."}</p>}
      </section>

      <div className="insight-columns"><section className="card insight-card"><small>{en ? "SIGNAL EVIDENCE" : "BUKTI SINYAL"}</small><h2>{en ? "Why was this district flagged?" : "Mengapa wilayah ini ditandai?"}</h2>
        <p className="muted">{en ? "The selected week has" : "Minggu terpilih memiliki"} <strong>{region.score ?? "—"}</strong> {en ? `active ${region.score === 1 ? "sector" : "sectors"}. Sources below are observed local rows, not national forecasts.` : "sektor aktif. Sumber di bawah adalah baris amatan lokal, bukan prakiraan nasional."}</p>
        {evidence.length ? <div className="evidence-list">{evidence.map((entry, i) => <div key={i} className="evidence-item"><div><b>{SECTOR[entry.sector]?.[en ? 0 : 1]}</b>{entry.rule && <span className="rule-pill">{entry.rule}</span>}</div>{entry.source && <small>{entry.source}</small>}<p>{entry.observed != null && entry.threshold != null ? en ? `Observed ${entry.observed} exceeded threshold ${entry.threshold}.` : `Amatan ${entry.observed} melampaui ambang ${entry.threshold}.` : entry.observed != null && entry.z != null ? en ? `Observed ${entry.observed}; ${Math.abs(entry.z)} standard deviations ${entry.z > 0 ? "above" : "below"} the local baseline.` : `Amatan ${entry.observed}; ${Math.abs(entry.z)} simpangan baku ${entry.z > 0 ? "di atas" : "di bawah"} garis dasar wilayah.` : en ? "A source event or anomaly met the stored signal rule." : "Peristiwa sumber atau anomali memenuhi aturan sinyal tersimpan."}</p><details><summary>{en ? "Original rule evidence" : "Bukti aturan asli"}</summary><p>{entry.reason}</p></details></div>)}</div> : <p className="empty-insight">{en ? "No active sector reason is stored for this district and week." : "Tidak ada alasan sektor aktif yang tersimpan untuk wilayah dan minggu ini."}</p>}
        {observed.length > 0 && <><h3>{en ? "Reported values this week" : "Nilai yang dilaporkan minggu ini"}</h3><div className="observed-list">{observed.map((row, i) => <div key={i}><span>{LABELS[row.metric]?.[en ? 0 : 1]} · {row.source}</span><strong>{row.value}</strong></div>)}</div></>}
        <p className="small muted">{en ? "Animal signals can also come from nearby districts or monthly reports; rainfall and temperature may lead the selected week. Open district detail for full provenance." : "Sinyal hewan dapat berasal dari wilayah tetangga atau laporan bulanan; hujan dan suhu dapat mendahului minggu terpilih. Buka detail wilayah untuk asal data lengkap."}</p>
        <Link className="text-link" href={`/wilayah/${region.code}/`}>{en ? "Full district evidence" : "Bukti wilayah lengkap"} →</Link>
      </section>
      <section className="card insight-card"><small>{en ? "FOLLOW-UP" : "TINDAK LANJUT"}</small><h2>{en ? "Signal to response" : "Dari sinyal ke respons"}</h2>
        <p className="muted">{en ? "Recorded milestones for this district and ISO week. Unrecorded steps remain pending or unknown." : "Tahap yang tercatat untuk wilayah dan minggu ISO ini. Tahap tanpa catatan tetap menunggu atau belum diketahui."}</p>
        {region.score != null && region.score < 2 && <p className="small muted">{en ? "Cross-sector coordination is normally used for signals in at least two sectors." : "Koordinasi lintas sektor biasanya digunakan untuk sinyal di setidaknya dua sektor."}</p>}
        <ol className="response-steps">
          <li><span className={timeline?.calculated_at ? "step-done" : ""}/><div><strong>{en ? "Signal calculated" : "Sinyal dihitung"}</strong><small>{formatTime(timeline?.calculated_at || null, language)}</small></div></li>
          <li><span className={lastSent ? "step-done" : ""}/><div><strong>{en ? "Coordination sent" : "Koordinasi dikirim"}</strong><small>{lastSent ? `${formatTime(lastSent.sent_at, language)} · ${timeline?.notifications.length} ${en ? "notifications" : "notifikasi"}` : en ? "No linked notification" : "Belum ada notifikasi terkait"}</small></div></li>
          <li><span className={timeline?.verified_at ? "step-done" : ""}/><div><strong>{en ? "Verified" : "Diverifikasi"}</strong><small>{timeline?.verified_at ? `${formatTime(timeline.verified_at, language)} · ${VERIFICATION[timeline.verification || ""]?.[en ? 0 : 1] || timeline.verification}` : en ? "Not recorded" : "Belum tercatat"}</small></div></li>
          <li><span className={timeline?.action_recorded || lastResponse ? "step-done" : ""}/><div><strong>{en ? "Response recorded" : "Respons dicatat"}</strong><small>{lastResponse?.responded_at ? formatTime(lastResponse.responded_at, language) : timeline?.action_recorded ? en ? "Action text recorded; time unavailable" : "Teks upaya tercatat; waktu tidak tersedia" : en ? "Not recorded" : "Belum tercatat"}</small></div></li>
          <li><span className={timeline?.notifications.length && timeline.notifications.every(n => n.status === "selesai") ? "step-done" : ""}/><div><strong>{en ? "Coordination closed" : "Koordinasi selesai"}</strong><small>{timeline?.notifications.length && timeline.notifications.every(n => n.status === "selesai") ? en ? "All linked notifications closed; closure time not recorded" : "Semua notifikasi terkait selesai; waktu penutupan tidak tercatat" : en ? "Not recorded" : "Belum tercatat"}</small></div></li>
        </ol>
        {overdue > 0 && <p className="overdue-note">{overdue} {en ? "linked notifications are overdue" : "notifikasi terkait melewati tenggat"}</p>}
        {timeline?.review_status && <p className="small muted">{en ? "Analyst review status" : "Status tinjauan analis"}: {REVIEW[timeline.review_status]?.[en ? 0 : 1] || timeline.review_status}</p>}
        <Link className="text-link" href="/koordinasi/">{en ? "Open coordination" : "Buka koordinasi"} →</Link>
      </section></div>
    </>}
  </>;
}
