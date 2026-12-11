"use client";

import { createContext, useContext, useRef, useState } from "react";
import { mockAssistant, predictAdmission } from "../lib/adapters";
import type { AdmissionData, ChatMessage, ClinicalObservation, PredictionResult } from "../lib/contracts";
import { admission } from "../lib/fixture";

type Chat = { messages: ChatMessage[]; pending: boolean; error: string };
type ChatRole = "doctor" | "patient";

function useDemoState() {
  const [data, setData] = useState(admission);
  const [loaded, setLoaded] = useState(false);
  const [observations, setObservations] = useState<ClinicalObservation[]>([]);
  const [assessment, setAssessment] = useState<{ result: PredictionResult; inputs: AdmissionData } | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [chats, setChats] = useState<Partial<Record<ChatRole, Chat>>>({});
  const generation = useRef(0);

  function loadDemo(showCase: boolean) {
    generation.current += 1;
    setLoaded(showCase);
    setData(admission);
    setObservations([]);
    setAssessment(null);
    setChats({});
    setPending(false);
    setError("");
  }

  async function analyze() {
    const run = generation.current;
    const inputs = data;
    setPending(true);
    setError("");
    try {
      const result = await predictAdmission(inputs);
      if (run === generation.current) setAssessment({ result, inputs });
    } catch (failure) {
      if (run === generation.current) setError(failure instanceof Error ? failure.message : "Analysis is unavailable.");
    } finally {
      if (run === generation.current) setPending(false);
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
    loaded, loadDemo, data, setData, observations,
    addObservation: (observation: ClinicalObservation) => setObservations((previous) => [observation, ...previous]),
    result: assessment?.result, stale, pending, error, analyze, chats, ask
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
