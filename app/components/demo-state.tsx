"use client";

import { createContext, useContext, useRef, useState } from "react";
import { mockAssistant, runDoctorWorkflow } from "../lib/adapters";
import type { ChatMessage, ClinicalObservation, PredictionResult, DoctorIntake, DoctorEvent, DoctorReport, Evidence } from "../lib/contracts";
import { admission, patient } from "../lib/fixture";

type Chat = { messages: ChatMessage[]; pending: boolean; error: string };
type ChatRole = "doctor" | "patient";
type Stage = Extract<DoctorEvent, { stage: unknown }>["stage"];
export type ReviewDecision = { status: "accepted" | "edited" | "rejected"; note?: string };
const fixture: DoctorIntake = { ...admission, patient, medicationWindowComplete: false };

function useDemoState() {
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
    saveDecision: (medication: string, decision: ReviewDecision) =>
      setDecisions((previous) => ({ ...previous, [medication]: decision }))
  };
}

const DemoContext = createContext<ReturnType<typeof useDemoState> | null>(null);

export function DemoProvider({ children }: { children: React.ReactNode }) {
  const state = useDemoState();
  return <DemoContext.Provider value={state}>{children}</DemoContext.Provider>;
}

export function useDemo() {
  const state = useContext(DemoContext);
  if (!state) throw new Error("DemoProvider is required");
  return state;
}
