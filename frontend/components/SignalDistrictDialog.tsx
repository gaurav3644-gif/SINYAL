"use client";

import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import type { Language } from "@/lib/types";

export type ScoredDistrict = { code: string; name: string; province: string };

export default function SignalDistrictDialog({ score, title, week, districts, language, onSelect, onClose }: {
  score: 1 | 2 | 3 | null;
  title: string;
  week: string;
  districts: ScoredDistrict[];
  language: Language;
  onSelect: (code: string) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const en = language === "en";

  useEffect(() => {
    if (score !== null && !dialog.current?.open) dialog.current?.showModal();
    if (score === null && dialog.current?.open) dialog.current.close();
    setQuery("");
  }, [score]);

  const matches = districts.filter(item => `${item.name} ${item.province} ${item.code}`.toLocaleLowerCase()
    .includes(query.trim().toLocaleLowerCase()));

  return <dialog ref={dialog} className="signal-district-dialog" aria-labelledby="signal-district-title"
    onClose={onClose} onClick={event => { if (event.target === event.currentTarget) dialog.current?.close(); }}>
    <div className="signal-district-head"><div><small>{week}</small><h2 id="signal-district-title">{title}</h2>
      <p>{districts.length} {en ? "districts or cities" : "kabupaten atau kota"}</p></div>
      <button className="signal-district-close" type="button" aria-label={en ? "Close district list" : "Tutup daftar wilayah"} onClick={() => dialog.current?.close()}><X size={20}/></button>
    </div>
    {districts.length > 0 && <label className="signal-district-search">{en ? "Find a district or city" : "Cari kabupaten atau kota"}
      <input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder={en ? "Search by name or province" : "Cari nama atau provinsi"}/>
    </label>}
    {matches.length > 0 ? <ul className="signal-district-list">{matches.map(item => <li key={item.code}><button type="button" onClick={() => { onSelect(item.code); dialog.current?.close(); }}>
      <strong>{item.name}</strong><span>{item.province || item.code}</span>
    </button></li>)}</ul> : <p className="signal-district-empty">{districts.length === 0
      ? en ? "No districts or cities are in this category for the selected week." : "Tidak ada kabupaten atau kota dalam kategori ini pada minggu terpilih."
      : en ? "No districts or cities match your search." : "Tidak ada kabupaten atau kota yang cocok dengan pencarian Anda."}</p>}
  </dialog>;
}
