"use client";

import { createContext, useContext, useRef, useState } from "react";
import { draftPlan, mockAssistant, runDoctorWorkflow } from "../lib/adapters";
import type { ChatMessage, ClinicalObservation, PredictionResult, DoctorIntake, DoctorEvent, DoctorReport, Draft, Evidence } from "../lib/contracts";
import { admission, patient } from "../lib/fixture";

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
