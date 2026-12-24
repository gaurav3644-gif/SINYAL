"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import Shell from "./Shell";
import type { FrontendState } from "@/lib/types";

export default function DashboardFrame({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const active = pathname.startsWith("/prakiraan") ? "forecast" : "map";
  const [state, setState] = useState<FrontendState | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let mounted = true;
    fetch("/frontend/state/?page=map", { credentials: "include", cache: "no-store" })
      .then(async response => {
        if (response.redirected || response.status === 401 || response.status === 403) {
          window.location.href = `/masuk/?next=${encodeURIComponent(pathname)}`;
          return null;
        }
        if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) throw Error();
        return response.json() as Promise<FrontendState>;
      })
      .then(value => { if (mounted && value) setState(value); })
      .catch(() => { if (mounted) setError(true); });
    return () => { mounted = false; };
  }, []);

  if (error) return <div className="loading-state">SINYAL could not reach the Django server. Please reload the page.</div>;
  if (!state) return <div className="loading-state">Loading SINYAL…</div>;
  return <Shell state={state} active={active}>{children}</Shell>;
}
