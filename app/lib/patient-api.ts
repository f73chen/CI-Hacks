import type { SymptomId, SymptomReport } from "./contracts";

export type PatientMode = "demo" | "live";
export type ProcessedText = Pick<SymptomReport, "matched" | "other"> & { english: string; notes: string[] };

async function post<T>(path: string, mode: PatientMode, body: BodyInit, type: string): Promise<T> {
  const response = await fetch(`${path}?mode=${mode}`, { method: "POST", headers: { "Content-Type": type }, body });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data || "error" in data) throw new Error(data?.error ?? "The patient AI step is unavailable.");
  return data as T;
}

export function processReportText(
  mode: PatientMode,
  text: string,
  language: "en" | "hi",
  reporter: SymptomReport["reporter"],
  tapped: SymptomId[]
) {
  return post<ProcessedText>("/api/patient/report", mode, JSON.stringify({ text, language, reporter, tapped }), "application/json");
}

export function transcribeSpeech(mode: PatientMode, wav: Blob) {
  return post<{ text: string; notes: string[] }>("/api/patient/transcribe", mode, wav, "audio/wav");
}
