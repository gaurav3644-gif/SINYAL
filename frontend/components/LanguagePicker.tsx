"use client";

import { Check, ChevronDown } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Language } from "@/lib/types";

const languages: { code: Language; name: string; flag: string }[] = [
  { code: "en", name: "English", flag: "/static/surveilans/flags/gb.svg" },
  { code: "id", name: "Bahasa Indonesia", flag: "/static/surveilans/flags/id.svg" },
];

export default function LanguagePicker({ language }: { language: Language }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const selected = languages.find(item => item.code === language) || languages[0];

  useEffect(() => {
    function closeOnOutside(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("pointerdown", closeOnOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, []);

  async function change(next: Language) {
    if (next === language) { setOpen(false); return; }
    setBusy(true);
    setError(false);
    try {
      const response = await fetch("/api/language/", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language: next }),
      });
      if (!response.ok) throw new Error("Language could not be saved");
      window.location.reload();
    } catch {
      setError(true);
      setBusy(false);
    }
  }

  return <div className="language-picker" ref={root}>
    <button className="language-trigger" type="button" aria-label={`${selected.name}. ${language === "en" ? "Choose language" : "Pilih bahasa"}`}
      aria-haspopup="menu" aria-expanded={open} title={selected.name} disabled={busy} onClick={() => setOpen(value => !value)}>
      <img src={selected.flag} alt="" width="26" height="17"/><ChevronDown size={14} aria-hidden="true"/>
    </button>
    {open && <div className="language-options" role="menu" aria-label={language === "en" ? "Language" : "Bahasa"}>
      <span className="language-options-title">{language === "en" ? "LANGUAGE" : "BAHASA"}</span>
      {languages.map(item => <button key={item.code} type="button" role="menuitemradio" aria-checked={language === item.code}
        className={language === item.code ? "selected" : undefined} lang={item.code} disabled={busy} onClick={() => change(item.code)}>
        <img src={item.flag} alt="" width="24" height="16"/><span>{item.name}</span>{language === item.code && <Check size={15} aria-hidden="true"/>}
      </button>)}
      {error && <span className="language-error" role="alert">{language === "en" ? "Could not save language" : "Bahasa tidak tersimpan"}</span>}
    </div>}
  </div>;
}
