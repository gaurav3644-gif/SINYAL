"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { ArrowUp, Bot, MessageCircle, Plus, X } from "lucide-react";
import { useAgentPageContext } from "./AgentContext";
import type { FrontendState } from "@/lib/types";

type Message = { role: "user" | "assistant"; content: string; sources?: string[] };

export default function AgentPanel({ state }: { state: FrontendState }) {
  const en = state.language === "en";
  const { pageContext } = useAgentPageContext();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);

  useEffect(() => { if (open) field.current?.focus(); }, [open]);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages, busy]);
  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [open]);

  async function send(value: string) {
    const question = value.trim();
    if (!question || busy) return;
    const history = messages.map(({ role, content }) => ({ role, content }));
    setMessages(current => [...current, { role: "user", content: question }]);
    setDraft(""); setError(""); setBusy(true);
    try {
      const response = await fetch("/frontend/agent/", {
        method: "POST", credentials: "include", cache: "no-store",
        headers: { "Content-Type": "application/json", "X-CSRFToken": state.csrf_token },
        body: JSON.stringify({ message: question, history, context: pageContext }),
      });
      if (response.redirected || response.status === 401 || response.status === 403) {
        setError(en ? "Your session ended. Please sign in again." : "Sesi Anda berakhir. Silakan masuk kembali.");
        setMessages(current => current.slice(0, -1)); setDraft(question);
        return;
      }
      const result = await response.json();
      if (!response.ok) {
        setError(result.error === "not_configured"
          ? en ? "The agent is ready, but an administrator needs to add its API key." : "Agen siap, tetapi administrator perlu menambahkan kunci API."
          : result.error === "rate_limited"
            ? en ? "Please wait a minute before asking again." : "Mohon tunggu satu menit sebelum bertanya lagi."
            : en ? "The agent is temporarily unavailable. Please try again." : "Agen sementara tidak tersedia. Coba lagi.");
        setMessages(current => current.slice(0, -1)); setDraft(question);
        return;
      }
      setMessages(current => [...current, { role: "assistant", content: result.answer, sources: result.sources || [] }]);
    } catch {
      setError(en ? "Could not reach the agent. Please try again." : "Tidak dapat menghubungi agen. Coba lagi.");
      setMessages(current => current.slice(0, -1)); setDraft(question);
    } finally { setBusy(false); }
  }

  function submit(event: FormEvent) { event.preventDefault(); void send(draft); }
  const suggestions = en
    ? ["What does the selected week's map show?", "Why might data be missing?", "How are forecasts different from signals?"]
    : ["Apa arti peta minggu yang dipilih?", "Mengapa data bisa tidak tersedia?", "Apa perbedaan prakiraan dan sinyal?"];

  return <>
    <button className="agent-launcher" type="button" aria-expanded={open} aria-controls="sinyal-agent-panel"
      onClick={() => setOpen(value => !value)}><Bot size={17}/>{en ? "Agent" : "Agen"}</button>
    {open && <><div className="agent-scrim" onClick={() => setOpen(false)}/>
      <aside id="sinyal-agent-panel" className="agent-panel" aria-label={en ? "SINYAL agent" : "Agen SINYAL"}>
        <div className="agent-head"><div className="agent-identity"><span className="agent-symbol"><Bot size={19}/></span><div><strong>SINYAL Agent</strong><small>{en ? "Your dashboard guide" : "Panduan dasbor Anda"}</small></div></div>
          <div className="agent-head-actions"><button type="button" title={en ? "New chat" : "Percakapan baru"} aria-label={en ? "New chat" : "Percakapan baru"} onClick={() => { setMessages([]); setError(""); }}><Plus size={18}/></button><button type="button" title={en ? "Close" : "Tutup"} aria-label={en ? "Close" : "Tutup"} onClick={() => setOpen(false)}><X size={18}/></button></div></div>
        <div className="agent-chat" role="log" aria-live="polite">
          {!messages.length && <div className="agent-empty"><span className="agent-empty-icon"><MessageCircle size={23}/></span><h2>{en ? "Ask about SINYAL" : "Tanyakan tentang SINYAL"}</h2><p>{en ? "I can explain the selected map, district reports, signal evidence, and forecasts using current SINYAL data." : "Saya dapat menjelaskan peta terpilih, laporan wilayah, bukti sinyal, dan prakiraan dengan data SINYAL saat ini."}</p><div className="agent-suggestions">{suggestions.map(item => <button key={item} type="button" onClick={() => void send(item)}>{item}</button>)}</div></div>}
          {messages.map((message, index) => <div key={index} className={`agent-message agent-${message.role}`}><span className="agent-message-label">{message.role === "user" ? en ? "You" : "Anda" : "SINYAL Agent"}</span><p>{message.content}</p>{!!message.sources?.length && <div className="agent-sources">{message.sources.filter(path => path.startsWith("/")).map(path => <a key={path} href={path}>{en ? "View source" : "Lihat sumber"} ↗</a>)}</div>}</div>)}
          {busy && <div className="agent-thinking" role="status">{en ? "Checking SINYAL data…" : "Memeriksa data SINYAL…"}</div>}
          {error && <div className="agent-error" role="alert">{error}</div>}
          <div ref={bottom}/>
        </div>
        <form className="agent-composer" onSubmit={submit}><label htmlFor="agent-question" className="agent-composer-label">{en ? "Ask a question" : "Ajukan pertanyaan"}</label><div className="agent-input-wrap"><textarea id="agent-question" ref={field} rows={3} maxLength={2000} value={draft} onChange={event => setDraft(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void send(draft); } }} placeholder={en ? "What would you like to know?" : "Apa yang ingin Anda ketahui?"}/><button type="submit" disabled={!draft.trim() || busy} aria-label={en ? "Send message" : "Kirim pesan"}><ArrowUp size={19}/></button></div><small>{en ? "Your question and relevant dashboard data are sent to OpenAI. Check original records before making decisions." : "Pertanyaan dan data dasbor terkait dikirim ke OpenAI. Periksa catatan asli sebelum mengambil keputusan."}</small></form>
      </aside></>}
  </>;
}
