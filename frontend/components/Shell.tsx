"use client";

import Link from "next/link";
import { Activity, ArrowUpRight, Database, Map, ShieldCheck } from "lucide-react";
import LanguagePicker from "./LanguagePicker";
import WhatsAppLinks from "./WhatsAppLinks";
import AgentPanel from "./AgentPanel";
import HomeAccountMenu from "./HomeAccountMenu";
import { AgentContextProvider } from "./AgentContext";
import type { FrontendState, Language } from "@/lib/types";

export default function Shell({ state, active, children }: {
  state: FrontendState; active: "map" | "forecast"; children: React.ReactNode;
}) {
  const language: Language = state.language;
  const en = language === "en";
  return <AgentContextProvider page={active}><div className="app-shell">
    <header className="dashboard-header">
      <div className="header-top">
        <Link href="/" className="brand"><img className="brand-mark" src="/static/surveilans/img/sinyal-mark.svg" alt="" width="39" height="39"/><strong>SINYAL</strong></Link>
        <div className="header-actions"><AgentPanel state={state}/><LanguagePicker language={language} />
          <HomeAccountMenu username={state.username} csrfToken={state.csrf_token} accountMenuLabel={en ? "Account menu" : "Menu akun"} profileLabel={en ? "My profile" : "Profil saya"} signOutLabel={en ? "Sign out" : "Keluar"}/></div>
      </div>
      <nav className="main-nav" aria-label={en ? "Main navigation" : "Navigasi utama"}>
        <Link className={active === "map" ? "active" : ""} href="/peta/"><Map size={16}/>{en ? "Signal map" : "Peta sinyal"}</Link>
        <Link className={active === "forecast" ? "active" : ""} href="/prakiraan/"><Activity size={16}/>{en ? "Forecast" : "Prakiraan"}</Link>
        <a href="/tinjauan/"><ShieldCheck size={16}/>{en ? "Review findings" : "Tinjauan temuan"}</a>
        <a href="/koordinasi/"><ArrowUpRight size={16}/>{en ? "Coordination" : "Koordinasi"}</a>
        <details><summary><Database size={16}/>{en ? "Data and manage" : "Data dan kelola"}</summary><div className="nav-menu">
          <a href="/sumber-publik/">{en ? "Public sources" : "Sumber publik"}</a><a href="/unggah/">{en ? "Upload data" : "Unggah data"}</a><a href="/ekspor/">{en ? "Export data" : "Ekspor data"}</a>
          {state.is_staff && <a href="/admin/">{en ? "Admin portal" : "Portal admin"}</a>}
        </div></details>
        <a href="/tentang/">{en ? "Methods" : "Metode"}</a>
      </nav>
    </header>
    <main className="dashboard-main">{children}</main>
    <footer className="footer">SINYAL · {en ? "Aggregate weekly data only. No individual records." : "Hanya data agregat mingguan. Tanpa data individu."}<WhatsAppLinks /></footer>
  </div></AgentContextProvider>;
}
