"use client";

import { createContext, useContext, useState } from "react";

export type AgentPageContext = { page: "map" | "forecast"; district?: string; province?: string; week?: string };

const Context = createContext<{
  pageContext: AgentPageContext;
  setPageContext: (value: AgentPageContext) => void;
} | null>(null);

export function AgentContextProvider({ page, children }: { page: "map" | "forecast"; children: React.ReactNode }) {
  const [pageContext, setPageContext] = useState<AgentPageContext>({ page });
  return <Context.Provider value={{ pageContext, setPageContext }}>{children}</Context.Provider>;
}

export function useAgentPageContext() {
  const context = useContext(Context);
  if (!context) throw new Error("Agent context is unavailable");
  return context;
}
