"use client";

import { useEffect, useState } from "react";
import Shell from "./Shell";
import type { FrontendState } from "@/lib/types";

export default function ProtectedPage({ page, children }: {
  page: "map" | "forecast";
  children: (state: FrontendState) => React.ReactNode;
}) {
  const [state, setState] = useState<FrontendState | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    let active = true;
    fetch(`/frontend/state/?page=${page}`, { credentials: "include", cache: "no-store" })
      .then(async response => {
        if (response.redirected || response.status === 401 || response.status === 403) {
          window.location.href = `/masuk/?next=/${page === "map" ? "peta" : "prakiraan"}/`;
          return null;
        }
        if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) throw Error("Backend unavailable");
        return response.json() as Promise<FrontendState>;
      }).then(data => { if (active && data) setState(data); })
      .catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [page]);
  if (error) return <div className="loading-state">SINYAL could not reach the Django server. Start Django on port 8000 and reload.</div>;
  if (!state) return <div className="loading-state">Loading SINYAL…</div>;
  return <Shell state={state} active={page}>{children(state)}</Shell>;
}
