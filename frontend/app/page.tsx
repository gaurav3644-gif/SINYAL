import { cookies } from "next/headers";
import Link from "next/link";
import { Activity, ArrowRight, Database, HeartPulse, Leaf, PawPrint, ShieldCheck } from "lucide-react";
import LanguagePicker from "@/components/LanguagePicker";
import { HomeReveal, HomeSectorCard } from "@/components/HomeMotion";
import WhatsAppLinks from "@/components/WhatsAppLinks";
import type { Language } from "@/lib/types";

const copy = {
  en: {
    nav: ["Home", "Sectors", "How it works", "FAQ"], login: "Sign in", dashboard: "Dashboard", badge: "One Health Early Warning System",
    title: "Early detection.", title2: "Integrated response.", intro: "SINYAL connects human, animal, and environmental health data to identify risks early and coordinate cross-sector follow-up.",
    open: "Open the dashboard", how: "See how it works", sectors: "Three monitoring sectors",
    sector: ["Human health", "Animal health", "Environment"],
    sectorText: ["Trends in influenza-like illness (ILI) and severe acute respiratory infections (SARI).", "Reports of sudden death and positive laboratory results in animals.", "Changes in rainfall and air temperature compared with local patterns."],
    process: "From data to follow-up", steps: ["Data collection", "Report validation", "Signal triangulation", "Review and coordination"],
    stepText: ["Public and agency data are arranged by region and reporting period.", "Reports are checked for valid columns, regions, dates, and values.", "SINYAL flags districts or cities where multiple sectors show signals in the same week.", "Analysts review evidence and coordinate follow-up."],
    faq: "Frequently asked questions", questions: ["Does a signal mean an outbreak has occurred?", "How often is data updated?", "Does SINYAL display personal data?", "How do I get access?"],
    answers: ["A signal means an indicator crossed a monitoring threshold. Analysts verify findings before action.", "The map uses ISO weeks. Each data source has its own reporting schedule.", "No. SINYAL shows aggregate district or city data, without patient identities.", "Create an account on the sign-in page. An administrator must activate it before dashboard access."],
    credit: "Created and managed by", creditText: "PiTensor supports the design, development, and ongoing operation of SINYAL.",
    closing: "Ready to explore the signals?", closingAction: "Open SINYAL",
  },
  id: {
    nav: ["Beranda", "Sektor", "Cara kerja", "FAQ"], login: "Masuk", dashboard: "Dasbor", badge: "Sistem Kewaspadaan Dini One Health",
    title: "Deteksi dini.", title2: "Respons terpadu.", intro: "SINYAL menghubungkan data kesehatan manusia, hewan, dan lingkungan untuk mengenali risiko lebih awal dan mengoordinasikan tindak lanjut lintas sektor.",
    open: "Buka dasbor", how: "Lihat cara kerja", sectors: "Tiga sektor pemantauan",
    sector: ["Kesehatan manusia", "Kesehatan hewan", "Lingkungan"],
    sectorText: ["Tren penyakit mirip influenza (ILI) dan infeksi saluran pernapasan akut berat (SARI).", "Laporan kematian mendadak dan hasil laboratorium positif pada hewan.", "Perubahan curah hujan dan suhu udara dibandingkan dengan pola lokal."],
    process: "Dari data hingga tindak lanjut", steps: ["Pengumpulan data", "Validasi laporan", "Triangulasi sinyal", "Tinjauan dan koordinasi"],
    stepText: ["Data publik dan instansi disusun menurut wilayah dan periode pelaporan.", "Laporan diperiksa menurut kolom, wilayah, tanggal, dan nilai.", "SINYAL menandai kabupaten atau kota ketika beberapa sektor menunjukkan sinyal pada minggu yang sama.", "Analis memeriksa bukti dan mengoordinasikan tindak lanjut."],
    faq: "Pertanyaan umum", questions: ["Apakah sinyal berarti sudah terjadi wabah?", "Seberapa sering data diperbarui?", "Apakah SINYAL menampilkan data pribadi?", "Bagaimana cara mendapatkan akses?"],
    answers: ["Sinyal berarti indikator melewati ambang pemantauan. Analis memverifikasi temuan sebelum bertindak.", "Peta memakai minggu ISO. Setiap sumber memiliki jadwal pelaporan sendiri.", "Tidak. SINYAL menyajikan data agregat kabupaten atau kota tanpa identitas pasien.", "Buat akun di halaman masuk. Administrator harus mengaktifkannya sebelum Anda dapat membuka dasbor."],
    credit: "Dibuat dan dikelola oleh", creditText: "PiTensor mendukung perancangan, pengembangan, dan pengelolaan SINYAL secara berkelanjutan.",
    closing: "Siap menjelajahi sinyal?", closingAction: "Buka SINYAL",
  },
};

export default async function Home() {
  const cookieStore = await cookies();
  const language: Language = cookieStore.get("sinyal_language")?.value === "en" ? "en" : "id";
  let signedIn = false;
  try {
    const response = await fetch(`${process.env.DJANGO_ORIGIN || "http://127.0.0.1:8000"}/frontend/auth/`, {
      headers: { cookie: cookieStore.toString() }, cache: "no-store",
    });
    if (response.ok) signedIn = (await response.json()).authenticated === true;
  } catch {
    // Keep the public homepage available if Django is temporarily unavailable.
  }
  const t = copy[language];
  const icons = [HeartPulse, PawPrint, Leaf];
  return <div className="home-page" lang={language}>
    <header className="home-nav"><Link className="brand" href="/"><span className="brand-icon"><Activity size={21}/></span><strong>SINYAL</strong></Link>
      <nav><a href="#top">{t.nav[0]}</a><a href="#sectors">{t.nav[1]}</a><a href="#process">{t.nav[2]}</a><a href="#faq">{t.nav[3]}</a></nav>
      <div className="home-actions"><LanguagePicker language={language}/><Link className="button button-primary" href={signedIn ? "/peta/" : "/masuk/"}>{signedIn ? t.dashboard : t.login}<ArrowRight size={17}/></Link></div>
    </header>
    <section className="hero" id="top"><div className="hero-shade"><div className="hero-inner">
      <HomeReveal><span className="hero-badge"><Activity size={16}/>{t.badge}</span></HomeReveal>
      <HomeReveal delay={0.1}><h1>{t.title}<br/><em>{t.title2}</em></h1></HomeReveal>
      <HomeReveal delay={0.2}><p>{t.intro}</p></HomeReveal>
      <HomeReveal delay={0.3}><div className="hero-actions"><Link className="button button-primary" href="/peta/">{t.open}<ArrowRight size={19}/></Link><a className="button button-outline" href="#process">{t.how}</a></div></HomeReveal>
    </div></div></section>
    <section className="home-section" id="sectors"><div className="wide"><span className="section-index">/0.1</span><h2>{t.sectors}</h2><div className="sector-cards">{t.sector.map((name, i) => {
      const Icon = icons[i]; return <HomeSectorCard index={i} key={name}><span className="sector-card-index">/0.{i + 1}</span><span className={`sector-icon sector-${i}`}><Icon size={28}/></span><h3>{name}</h3><p>{t.sectorText[i]}</p></HomeSectorCard>;
    })}</div></div></section>
    <section className="home-section process-section" id="process"><HomeReveal className="wide split" onScroll><div><span className="section-index">/0.2</span><span className="eyebrow">{t.nav[2]}</span><h2>{t.process}</h2></div><div className="accordion">{t.steps.map((step, i) => <details key={step} open={i === 0}><summary><span className="step-number">/0.{i + 1}</span><span className="step-icon">{i === 0 ? <Database/> : i === 1 ? <ShieldCheck/> : <Activity/>}</span>{step}</summary><p>{t.stepText[i]}</p></details>)}</div></HomeReveal></section>
    <section className="home-section" id="faq"><HomeReveal className="wide split" onScroll><div><span className="section-index">/0.3</span><span className="eyebrow">FAQ</span><h2>{t.faq}</h2></div><div className="accordion">{t.questions.map((q, i) => <details key={q}><summary><span className="step-number">/0.{i + 1}</span>{q}</summary><p>{t.answers[i]}</p></details>)}</div></HomeReveal></section>
    <section className="closing-cta"><div><span className="section-index">/0.4</span><span>{t.closing}</span></div><Link href={signedIn ? "/peta/" : "/masuk/"}>{t.closingAction}<ArrowRight size={28}/></Link></section>
    <footer className="home-footer"><div className="credit"><strong>{t.credit}</strong><img src="/static/surveilans/img/pitensor_logo_green.svg" alt="PiTensor" width="125" height="34"/><p>{t.creditText}</p></div><WhatsAppLinks /></footer>
  </div>;
}
