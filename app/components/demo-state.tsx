"use client";

import { createContext, useContext, useRef, useState } from "react";
import { draftPlan, mockAssistant, runDoctorWorkflow } from "../lib/adapters";
import type { ChatMessage, ClinicalObservation, PredictionResult, DoctorIntake, DoctorEvent, DoctorReport, Draft, Evidence, SymptomReport } from "../lib/contracts";
import { admission, patient } from "../lib/fixture";
import { processReportText, type PatientMode } from "../lib/patient-api";

export type ReportDraft = Pick<SymptomReport, "reporter" | "tapped" | "ateLastMeal"> & {
  text: { original: string; language: "en" | "hi"; input: "typed" | "spoken" } | null;
};

// The nurse view reads reports from the plan server (issue #8). The patient page posts each report
// there as a `symptom_report` event under the signed plan's patient id, and the AI completion as an
// `amend` of that event. If the server is down the report still reaches the nurse view in this browser.
const FALLBACK_PATIENT_ID = "gupta";
async function postReportEvent(type: "symptom_report" | "amend", detail: unknown, patientId: string): Promise<string | null> {
  try {
    const response = await fetch("/api/ward?to=event", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ patient: patientId, type, detail })
    });
    const data = (await response.json()) as { state?: { events?: { id?: string }[] } };
    const events = data.state?.events ?? [];
    return response.ok ? events[events.length - 1]?.id ?? null : null;
  } catch {
    return null;
  }
}
async function signedPatientId(): Promise<string> {
  try {
    const response = await fetch("/api/ward", { cache: "no-store" });
    const data = (await response.json()) as { plans?: { patient: { id: string } }[] };
    return data.plans?.[0]?.patient.id ?? FALLBACK_PATIENT_ID;
  } catch {
    return FALLBACK_PATIENT_ID;
  }
}

type Chat = { messages: ChatMessage[]; pending: boolean; error: string };
type ChatRole = "doctor" | "patient";
type Stage = Extract<DoctorEvent, { stage: unknown }>["stage"];
export type ReviewDecision = { status: "accepted" | "edited" | "rejected"; note?: string };
const fixture: DoctorIntake = { ...admission, patient, medicationWindowComplete: false };

function useDemoState(guptaNote: string) {
  const [data, setData] = useState(fixture);
  const [loaded, setLoaded] = useState(false);
  const [observations, setObservations] = useState<ClinicalObservation[]>([]);
  const [assessment, setAssessment] = useState<{ result: PredictionResult; inputs: DoctorIntake } | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [chats, setChats] = useState<Partial<Record<ChatRole, Chat>>>({});
  const generation = useRef(0);
  const activeRun = useRef<AbortController | null>(null);
  const [progress, setProgress] = useState<Stage | null>(null);
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [report, setReport] = useState<DoctorReport | null>(null);
  const [decisions, setDecisions] = useState<Record<string, ReviewDecision>>({});
  const [mode, setMode] = useState<"demo" | "live">("demo");
  // Plan flow: the pasted note, what extract_note() read from it, and the unsigned plan.
  const [note, setNote] = useState(guptaNote);
  const [draft, setDraft] = useState<{ result: Draft; note: string } | null>(null);
  const [noteStatus, setNoteStatus] = useState<{ pending: boolean; error: string }>({ pending: false, error: "" });
  const noteRun = useRef<AbortController | null>(null);

  const [reports, setReports] = useState<SymptomReport[]>([]);
  const [patientMode, setPatientMode] = useState<PatientMode>("demo");

  function updateReport(id: string, change: (report: SymptomReport) => SymptomReport) {
    setReports((previous) => previous.map((report) => report.id === id ? change(report) : report));
  }

  // Saves the report right away, so the nurse view has the taps and words before any AI step finishes.
  // Then, if there are words, translation and matching fill in the rest of the same report.
  function submitSymptomReport(draft: ReportDraft): SymptomReport {
    const run = generation.current;
    const report: SymptomReport = {
      ...draft, id: crypto.randomUUID(), time: new Date().toISOString(),
      text: draft.text && { ...draft.text, english: draft.text.language === "en" ? draft.text.original : null },
      matched: [], other: [], ai: draft.text ? "pending" : "done", notes: []
    };
    setReports((previous) => [report, ...previous]);
    const posted = signedPatientId().then((patientId) => postReportEvent("symptom_report", report, patientId).then((eventId) => ({ patientId, eventId })));
    const text = draft.text;
    if (text) {
      processReportText(patientMode, text.original, text.language, draft.reporter, draft.tapped).then((result) => {
        if (run !== generation.current) return;
        const done = (current: SymptomReport): SymptomReport => ({
          ...current, text: current.text && { ...current.text, english: result.english },
          matched: result.matched, other: result.other, notes: result.notes, ai: "done"
        });
        updateReport(report.id, done);
        void posted.then(({ patientId, eventId }) => eventId && postReportEvent("amend", { id: eventId, detail: done(report) }, patientId));
      }, (failure: unknown) => {
        if (run !== generation.current) return;
        const message = failure instanceof Error ? failure.message : "The patient AI step is unavailable.";
        const failed = (current: SymptomReport): SymptomReport => ({ ...current, ai: "failed", notes: [message] });
        updateReport(report.id, failed);
        void posted.then(({ patientId, eventId }) => eventId && postReportEvent("amend", { id: eventId, detail: failed(report) }, patientId));
      });
    }
    return report;
  }

  function loadDemo(showCase: boolean) {
    generation.current += 1;
    activeRun.current?.abort();
    activeRun.current = null;
    setLoaded(showCase);
    setData(fixture);
    setMode("demo");
    setProgress(null);
    setEvidence([]);
    setReport(null);
    setDecisions({});
    setObservations([]);
    setReports([]);
    setAssessment(null);
    setChats({});
    setPending(false);
    setError("");
    noteRun.current?.abort();
    noteRun.current = null;
    setNote(guptaNote);
    setDraft(null);
    setNoteStatus({ pending: false, error: "" });
  }

  async function readNote() {
    if (noteRun.current) return;
    const run = new AbortController();
    noteRun.current = run;
    const text = note;
    setNoteStatus({ pending: true, error: "" });
    try {
      const result = await draftPlan(text, run.signal);
      if (noteRun.current === run) setDraft({ result, note: text });
      if (noteRun.current === run) setNoteStatus({ pending: false, error: "" });
    } catch (failure) {
      if (noteRun.current === run) setNoteStatus({ pending: false, error: failure instanceof Error ? failure.message : "The note could not be read." });
    } finally {
      if (noteRun.current === run) noteRun.current = null;
    }
  }

  function newIntake() {
    loadDemo(true);
    setData({
      note: "", glucose: null, hospitalMedications: null, medicationWindowComplete: false,
      patient: {
        ...patient, name: "", age: null, sex: "", diagnosis: "", history: [], homeMedications: [],
        labs: patient.labs.map((item) => ({ ...item, value: "", source: "Not documented" })),
        vitals: patient.vitals.map((item) => ({ ...item, value: "", source: "Not documented" }))
      }
    });
  }

  async function analyze() {
    if (activeRun.current) return;
    const run = new AbortController();
    activeRun.current = run;
    const inputs = data;
    setPending(true);
    setError("");
    setProgress("intake");
    setAssessment(null);
    setEvidence([]);
    setReport(null);
    setDecisions({});
    try {
      await runDoctorWorkflow(inputs, mode, (event) => {
        if (activeRun.current !== run) return;
        if ("stage" in event) setProgress(event.stage);
        if ("prediction" in event) setAssessment({ result: event.prediction, inputs });
        if ("evidence" in event) setEvidence(event.evidence);
        if ("report" in event) setReport(event.report);
      }, run.signal);
    } catch (failure) {
      if (activeRun.current === run) setError(failure instanceof Error ? failure.message : "Analysis is unavailable.");
    } finally {
      if (activeRun.current === run) {
        activeRun.current = null;
        setPending(false);
      }
    }
  }

  async function ask(role: ChatRole, question: string) {
    const run = generation.current;
    const messages: ChatMessage[] = [...(chats[role]?.messages ?? []), { speaker: "user", text: question }];
    setChats((previous) => ({ ...previous, [role]: { messages, pending: true, error: "" } }));
    try {
      const text = await mockAssistant(role, question);
      if (run === generation.current) {
        setChats((previous) => ({ ...previous, [role]: { messages: [...messages, { speaker: "assistant", text }], pending: false, error: "" } }));
      }
    } catch (failure) {
      if (run === generation.current) {
        const error = failure instanceof Error ? failure.message : "The assistant is unavailable.";
        setChats((previous) => ({ ...previous, [role]: { messages, pending: false, error } }));
      }
    }
  }

  const stale = Boolean(assessment && JSON.stringify(assessment.inputs) !== JSON.stringify(data));
  return {
    loaded, loadDemo, newIntake, data, setData, observations,
    addObservation: (observation: ClinicalObservation) => setObservations((previous) => [observation, ...previous]),
    result: assessment?.result, stale, pending, error, analyze, chats, ask, progress, evidence, report, mode, setMode, decisions,
    note, setNote, readNote, reading: draft?.result.reading, plan: draft?.result.plan ?? null, planError: draft?.result.planError ?? "",
    noteChanged: Boolean(draft && draft.note !== note), noteStatus,
    reports, submitSymptomReport, patientMode, setPatientMode,
    saveDecision: (medication: string, decision: ReviewDecision) =>
      setDecisions((previous) => ({ ...previous, [medication]: decision }))
  };
}

const DemoContext = createContext<ReturnType<typeof useDemoState> | null>(null);

export function DemoProvider({ children, guptaNote }: { children: React.ReactNode; guptaNote: string }) {
  const state = useDemoState(guptaNote);
  return <DemoContext.Provider value={state}>{children}</DemoContext.Provider>;
}

export function useDemo() {
  const state = useContext(DemoContext);
  if (!state) throw new Error("DemoProvider is required");
  return state;
}
