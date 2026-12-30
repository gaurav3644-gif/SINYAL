export type Language = "en" | "id";
export type MapProperty = {
  nama?: string; provinsi?: string;
  skor: number | null; manusia: boolean; hewan: boolean; lingkungan: boolean;
  ada: boolean[]; alasan: Record<string, string[]>; status?: string;
};
export type MapData = {
  minggu: string; tanggal: string; ringkas: Record<string, number>;
  props: Record<string, MapProperty>; konteks?: string[];
  kualitas?: { sementara?: boolean; pesan?: string[] };
};
export type MapInsights = {
  week: string;
  coverage: { kode: string; nama: string; n: number; ref: number | null; pct: number | null; rendah: boolean }[];
  region: null | {
    code: string; name: string; province: string; dates: string[]; score: number | null;
    data_present: boolean[] | null;
    series: Record<string, { source: string; values: (number | null)[] }[]>;
    sources: { sector: string; name: string; last_week: string; lag_weeks: number; reported_weeks_8: number; updated_at: string }[];
    week_reports: { sector: string; sources: string[] }[];
    observed: { sector: string; metric: string; source: string; value: number }[];
    evidence: { sector: string; source: string | null; reason: string; rule: string | null; observed: number | null; threshold: number | null; z: number | null }[];
    timeline: { calculated_at: string | null; review_status: string | null; verified_at: string | null;
      verification: string | null; action_recorded: boolean;
      notifications: { sent_at: string; sector: string; status: string; due_at: string | null; responded_at: string | null; overdue: boolean }[] };
  };
};
export type MapOverlayKind = "none" | "fire" | "rainfall" | "population";
export type MapLayers = {
  week: string; mode: string;
  layers: Record<Exclude<MapOverlayKind, "none">, {
    available: boolean; source: string; period: string;
    points: Record<string, { value: number; source: string; period: string; estimate?: boolean }>;
  }>;
};
export type Feature = GeoJSON.Feature<GeoJSON.Geometry, { kode: string; nama: string; provinsi: string }>;
export type FeatureCollection = GeoJSON.FeatureCollection<GeoJSON.Geometry, Feature["properties"]>;
export type Forecast = { x: string[]; median: (number | null)[]; b80: (number | null)[]; a80: (number | null)[]; model: string; batas: string };
export type NationalPanel = {
  x: string[]; ili: (number | null)[]; sari: (number | null)[];
  flu_pos?: (number | null)[]; pos_terakhir?: number | null;
  terakhir?: { fluid?: string | null; flunet?: string | null };
  sumber?: { sitasi: string; data_terakhir?: string; lag?: number }[];
  prakiraan_list?: { target: string; nama: string; horizon: number[]; batas: string; wis_relatif?: number; cakupan80?: number }[];
  prakiraan_ili?: Forecast; prakiraan?: Forecast;
};
export type FrontendState = {
  username: string; is_staff: boolean; language: Language; csrf_token: string;
  mode: string; weeks?: string[]; provinces?: { code: string; name: string }[];
  national?: NationalPanel | null;
};
