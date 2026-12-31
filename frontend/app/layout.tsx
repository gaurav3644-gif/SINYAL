import type { Metadata } from "next";
import { cookies } from "next/headers";
import "leaflet/dist/leaflet.css";
import "./styles.css";
import "./map-layers.css";
import "./map-insights-status.css";
import "./signal-district-dialog.css";
import "./district-weather.css";
import "./whatsapp-footer.css";
import "./agent.css";

export const metadata: Metadata = {
  title: "SINYAL · One Health Early Warning",
  description: "One Health surveillance and cross-sector response in Indonesia.",
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const language = (await cookies()).get("sinyal_language")?.value === "en" ? "en" : "id";
  return <html lang={language}><head><link rel="icon" type="image/svg+xml" href="/static/surveilans/img/sinyal-mark.svg" /><link rel="stylesheet" href="/static/surveilans/theme.css?v=4" /><link rel="stylesheet" href="/static/surveilans/palantir.css?v=20" /></head><body>{children}</body></html>;
}
