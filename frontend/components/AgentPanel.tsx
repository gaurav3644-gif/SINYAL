"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { ArrowUp, Bot, ImagePlus, MessageCircle, Plus, X } from "lucide-react";
import { useAgentPageContext } from "./AgentContext";
import type { FrontendState } from "@/lib/types";

type AttachedImage = { file: File; url: string };
type AnswerSegment = { text: string; url?: string; title?: string };
type Message = { role: "user" | "assistant"; content: string; sources?: string[]; citations?: {url: string; title: string}[]; segments?: AnswerSegment[]; images?: AttachedImage[]; imageNames?: string[] };
const MAX_IMAGES = 3;
const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp"];

function formattedAnswer(text: string) {
  return text.split(/(\*\*[^*\n]+\*\*)/g).map((part, index) =>
    part.startsWith("**") && part.endsWith("**")
      ? <strong key={index}>{part.slice(2, -2)}</strong>
      : part);
}

export default function AgentPanel({ state }: { state: FrontendState }) {
  const en = state.language === "en";
  const { pageContext } = useAgentPageContext();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [restored, setRestored] = useState(false);
  const [draft, setDraft] = useState("");
  const [images, setImages] = useState<AttachedImage[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const chat = useRef<HTMLDivElement>(null);
  const launcher = useRef<HTMLButtonElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const imageInput = useRef<HTMLInputElement>(null);
  const imageUrls = useRef<string[]>([]);
  const storageKey = `sinyal-agent-chat:${state.username}`;

  useEffect(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(storageKey) || "[]");
      if (Array.isArray(saved)) setMessages(saved.slice(-20).filter((item): item is Message =>
        item && (item.role === "user" || item.role === "assistant") && typeof item.content === "string"));
      setOpen(sessionStorage.getItem(`${storageKey}:open`) === "1");
    } catch { /* Ignore unavailable or invalid browser storage. */ }
    setRestored(true);
  }, [storageKey]);

  useEffect(() => {
    if (!restored) return;
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(messages.slice(-20).map(({images: _images, ...item}) => item)));
    } catch { /* The chat remains available until navigation. */ }
  }, [messages, restored, storageKey]);
  useEffect(() => {
    if (!restored) return;
    try { sessionStorage.setItem(`${storageKey}:open`, open ? "1" : "0"); } catch { /* Ignore unavailable storage. */ }
  }, [open, restored, storageKey]);

  useEffect(() => () => { imageUrls.current.forEach(URL.revokeObjectURL); }, []);

  function addImages(files: FileList | null) {
    if (!files) return;
    const selected = Array.from(files);
    if (images.length + selected.length > MAX_IMAGES) {
      setError(en ? `Attach up to ${MAX_IMAGES} images.` : `Lampirkan maksimal ${MAX_IMAGES} gambar.`);
      return;
    }
    if (selected.some(file => !IMAGE_TYPES.includes(file.type) || !file.size || file.size > MAX_IMAGE_BYTES)) {
      setError(en ? "Use PNG, JPEG, or WebP images up to 5 MB each." : "Gunakan gambar PNG, JPEG, atau WebP, maksimal 5 MB per gambar.");
      return;
    }
    const added = selected.map(file => ({ file, url: URL.createObjectURL(file) }));
    imageUrls.current.push(...added.map(item => item.url));
    setImages(current => [...current, ...added]);
    setError("");
  }

  function removeImage(url: string) {
    setImages(current => current.filter(item => item.url !== url));
    imageUrls.current = imageUrls.current.filter(item => item !== url);
    URL.revokeObjectURL(url);
  }

  function newChat() {
    imageUrls.current.forEach(URL.revokeObjectURL);
    imageUrls.current = [];
    setMessages([]); setImages([]); setDraft(""); setError("");
  }

  useEffect(() => { if (open) field.current?.focus(); }, [open]);
  useEffect(() => { if (open && chat.current) chat.current.scrollTop = chat.current.scrollHeight; }, [messages, busy, open]);
  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") { setOpen(false); launcher.current?.focus(); } };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [open]);

  async function send(value: string) {
    const question = value.trim() || (images.length ? en ? "Please explain this image in the context of SINYAL." : "Tolong jelaskan gambar ini dalam konteks SINYAL." : "");
    if (!question || busy) return;
    const attachments = images;
    const history = messages.map(({ role, content }) => ({ role, content }));
    setMessages(current => [...current, { role: "user", content: question, images: attachments, imageNames: attachments.map(item => item.file.name) }]);
    setDraft(""); setImages([]); setError(""); setBusy(true);
    try {
      const body = new FormData();
      body.append("message", question);
      body.append("history", JSON.stringify(history));
      body.append("context", JSON.stringify(pageContext));
      attachments.forEach(item => body.append("images", item.file));
      const response = await fetch("/frontend/agent/", {
        method: "POST", credentials: "include", cache: "no-store",
        headers: { "X-CSRFToken": state.csrf_token }, body,
      });
      if (response.redirected || response.status === 401 || response.status === 403) {
        setError(en ? "Your session ended. Please sign in again." : "Sesi Anda berakhir. Silakan masuk kembali.");
        setMessages(current => current.slice(0, -1)); setDraft(value); setImages(attachments);
        return;
      }
      const result = await response.json();
      if (!response.ok) {
        setError(result.error === "not_configured"
          ? en ? "The agent is ready, but an administrator needs to add its API key." : "Agen siap, tetapi administrator perlu menambahkan kunci API."
          : result.error === "rate_limited"
            ? en ? "Please wait a minute before asking again." : "Mohon tunggu satu menit sebelum bertanya lagi."
            : result.error === "invalid_image" || result.error === "too_many_images"
              ? en ? "Image rejected. Attach up to three PNG, JPEG, or WebP images under 5 MB each." : "Gambar ditolak. Lampirkan maksimal tiga gambar PNG, JPEG, atau WebP di bawah 5 MB per gambar."
            : en ? "The agent is temporarily unavailable. Please try again." : "Agen sementara tidak tersedia. Coba lagi.");
        setMessages(current => current.slice(0, -1)); setDraft(value); setImages(attachments);
        return;
      }
      setMessages(current => [...current, { role: "assistant", content: result.answer, sources: result.sources || [], citations: result.citations || [], segments: result.segments || [] }]);
    } catch {
      setError(en ? "Could not reach the agent. Please try again." : "Tidak dapat menghubungi agen. Coba lagi.");
      setMessages(current => current.slice(0, -1)); setDraft(value); setImages(attachments);
    } finally { setBusy(false); }
  }

  function submit(event: FormEvent) { event.preventDefault(); void send(draft); }
  const suggestions = en
    ? ["What does the selected week's map show?", "Why might data be missing?", "How are forecasts different from signals?"]
    : ["Apa arti peta minggu yang dipilih?", "Mengapa data bisa tidak tersedia?", "Apa perbedaan prakiraan dan sinyal?"];

  return <>
    <button ref={launcher} className="agent-launcher" type="button" aria-expanded={open} aria-controls="sinyal-agent-panel"
      onClick={() => setOpen(value => !value)}><Bot size={17}/>{en ? "Agent" : "Agen"}</button>
    <div className={`agent-scrim${open ? " is-open" : ""}`} aria-hidden="true" onClick={() => { setOpen(false); launcher.current?.focus(); }}/>
      <aside id="sinyal-agent-panel" className={`agent-panel${open ? " is-open" : ""}`} aria-label={en ? "SINYAL agent" : "Agen SINYAL"} aria-hidden={!open} inert={!open}>
        <div className="agent-head"><div className="agent-identity"><span className="agent-symbol"><Bot size={19}/></span><div><strong>SINYAL Agent</strong><small className="agent-openai-credit"><img src="/static/surveilans/img/openai-blossom-white.svg" alt=""/>{en ? "Powered by OpenAI" : "Didukung oleh OpenAI"}</small></div></div>
          <div className="agent-head-actions"><button type="button" title={en ? "New chat" : "Percakapan baru"} aria-label={en ? "New chat" : "Percakapan baru"} onClick={newChat}><Plus size={18}/></button><button type="button" title={en ? "Close" : "Tutup"} aria-label={en ? "Close" : "Tutup"} onClick={() => { setOpen(false); launcher.current?.focus(); }}><X size={18}/></button></div></div>
        <div ref={chat} className="agent-chat" role="log" aria-live="polite">
          {!messages.length && <div className="agent-empty"><span className="agent-empty-icon"><MessageCircle size={23}/></span><h2>{en ? "Ask the SINYAL Agent" : "Tanyakan kepada Agen SINYAL"}</h2><p>{en ? "Ask about SINYAL data, images, or general topics. I can check current facts on the web." : "Tanyakan tentang data SINYAL, gambar, atau topik umum. Saya dapat memeriksa fakta terkini di web."}</p><div className="agent-suggestions">{suggestions.map(item => <button key={item} type="button" onClick={() => void send(item)}>{item}</button>)}</div></div>}
          {messages.map((message, index) => <div key={index} className={`agent-message agent-${message.role}`}><span className="agent-message-label">{message.role === "user" ? en ? "You" : "Anda" : "SINYAL Agent"}</span><p>{message.segments?.length ? message.segments.map((part, partIndex) => part.url ? <a className="agent-inline-citation" key={partIndex} href={part.url} title={part.title} target="_blank" rel="noopener noreferrer">{part.text}</a> : <span key={partIndex}>{message.role === "assistant" ? formattedAnswer(part.text) : part.text}</span>) : message.role === "assistant" ? formattedAnswer(message.content) : message.content}</p>{!!message.images?.length && <div className="agent-message-images">{message.images.map(item => <img key={item.url} src={item.url} alt={item.file.name}/>)}</div>}{!message.images?.length && !!message.imageNames?.length && <small className="agent-image-names">{message.imageNames.join(", ")}</small>}{!!message.sources?.length && <div className="agent-sources">{message.sources.filter(path => path.startsWith("/")).map(path => <a key={path} href={path}>{en ? "View source" : "Lihat sumber"} ↗</a>)}</div>}{!message.segments?.some(part => part.url) && !!message.citations?.length && <div className="agent-sources">{message.citations.map(item => <a key={item.url} href={item.url} target="_blank" rel="noopener noreferrer">{item.title} ↗</a>)}</div>}</div>)}
          {busy && <div className="agent-thinking" role="status">{en ? "Checking SINYAL data…" : "Memeriksa data SINYAL…"}</div>}
          {error && <div className="agent-error" role="alert">{error}</div>}
        </div>
        <form className="agent-composer" onSubmit={submit}>
          <label htmlFor="agent-question" className="agent-composer-label">{en ? "Ask a question" : "Ajukan pertanyaan"}</label>
          <input ref={imageInput} className="agent-file-input" type="file" accept="image/png,image/jpeg,image/webp" multiple onChange={event => { addImages(event.target.files); event.target.value = ""; }}/>
          {!!images.length && <div className="agent-pending-images">{images.map(item => <div key={item.url}><img src={item.url} alt={item.file.name}/><button type="button" onClick={() => removeImage(item.url)} aria-label={en ? `Remove ${item.file.name}` : `Hapus ${item.file.name}`}><X size={13}/></button></div>)}</div>}
          <div className="agent-input-wrap"><textarea id="agent-question" ref={field} rows={3} maxLength={2000} value={draft} onChange={event => setDraft(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void send(draft); } }} placeholder={en ? "What would you like to know?" : "Apa yang ingin Anda ketahui?"}/><button type="button" className="agent-attach" disabled={busy || images.length >= MAX_IMAGES} onClick={() => imageInput.current?.click()} aria-label={en ? "Attach images" : "Lampirkan gambar"} title={en ? "Attach images" : "Lampirkan gambar"}><ImagePlus size={19}/></button><button type="submit" disabled={(!draft.trim() && !images.length) || busy} aria-label={en ? "Send message" : "Kirim pesan"}><ArrowUp size={19}/></button></div>
          <small>{en ? "Your question, attached images, and relevant dashboard data are sent to OpenAI. General questions may use web search. Check original records before making decisions." : "Pertanyaan, gambar terlampir, dan data dasbor terkait dikirim ke OpenAI. Pertanyaan umum dapat menggunakan pencarian web. Periksa catatan asli sebelum mengambil keputusan."}</small>
        </form>
      </aside>
  </>;
}
