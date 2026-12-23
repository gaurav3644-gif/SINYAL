import type { Language } from "./types";

export function formatWeek(value: string | null | undefined, language: Language): string {
  if (!value) return "—";
  const match = /^(\d{4})-W0?(\d{1,2})$/.exec(value);
  if (!match) return value;
  return language === "en" ? `Week ${Number(match[2])}, ${match[1]}` : `Minggu ${Number(match[2])}, ${match[1]}`;
}

export function formatWeeksInText(value: string, language: Language): string {
  return value.replace(/\b(\d{4}-W\d{1,2})\b/g, week => formatWeek(week, language));
}
