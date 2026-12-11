"use client";

import { useEffect, useRef, useState } from "react";
import {
  BatteryLow, BellRing, Brain, Check, CircleHelp, Droplets, Eye, Frown, Hand, HeartPulse, LoaderCircle,
  MessageSquareOff, Mic, Moon, RotateCw, Send, Square, Utensils, Vibrate, Waves, Zap, type LucideIcon
} from "lucide-react";
import { useDemo } from "./demo-state";
import type { SymptomId, SymptomReport } from "../lib/contracts";
import { transcribeSpeech } from "../lib/patient-api";
import { symptomById, symptoms } from "../lib/symptoms";
import { startRecording, type Recording } from "../lib/wav";

const icons: Record<SymptomId, LucideIcon> = {
  trembling: Vibrate, sweating: Droplets, palpitations: HeartPulse, hunger: Utensils, confusion: CircleHelp,
  drowsiness: Moon, anxiety: Frown, nausea: Waves, tingling: Hand, "difficulty-concentrating": Brain,
  weakness: BatteryLow, "vision-changes": Eye, "slurred-speech": MessageSquareOff, headache: Zap, dizziness: RotateCw
};
const mealChoices = [["all", "All"], ["some", "Some"], ["none", "None"]] as const;
const reporterChoices = [["patient", "Me"], ["family", "Family"]] as const;
const hasHindiScript = (text: string) => /[ऀ-ॿ]/.test(text);
const MAX_SECONDS = 30;

export function PatientView() {
  const { submitSymptomReport } = useDemo();
  const [tapped, setTapped] = useState<SymptomId[]>([]);
  const [language, setLanguage] = useState<"en" | "hi">("en");
  const [text, setText] = useState("");
  const [spoken, setSpoken] = useState(false);
  const [sampleNote, setSampleNote] = useState("");
  const [ate, setAte] = useState<SymptomReport["ateLastMeal"]>(null);
  const [reporter, setReporter] = useState<SymptomReport["reporter"]>(null);
  const [sentAt, setSentAt] = useState("");
  const sentRef = useRef<HTMLParagraphElement>(null);
  const words = text.trim();

  // Send sits at the bottom of a long screen, so bring the confirmation into view.
  useEffect(() => {
    if (sentAt) sentRef.current?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [sentAt]);
  const canSend = tapped.length > 0 || words.length > 0 || ate !== null;
  const moreCount = tapped.filter((id) => symptomById[id].group === "more").length;

  function toggle(id: SymptomId) {
    setSentAt("");
    setTapped((previous) => previous.includes(id) ? previous.filter((item) => item !== id) : [...previous, id]);
  }

  function addSpeech(heard: string, notes: string[]) {
    setSentAt("");
    setText((previous) => previous.trim() ? `${previous.trim()} ${heard}` : heard);
    setSpoken(true);
    setSampleNote(notes.length ? "Offline demo: sample words, not your recording." : "");
  }

  function send() {
    if (!canSend) return;
    const report = submitSymptomReport({
      reporter, ateLastMeal: ate,
      tapped: symptoms.map((item) => item.id).filter((id) => tapped.includes(id)),
      text: words ? { original: words, language: hasHindiScript(words) ? "hi" : language, input: spoken ? "spoken" : "typed" } : null
    });
    setSentAt(new Date(report.time).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }));
    setTapped([]);
    setText("");
    setSpoken(false);
    setSampleNote("");
    setAte(null);
    setReporter(null);
  }

  return <div className="patient-screen">
    <p className="patient-bell" role="note"><BellRing size={20} /> <span><strong>Emergency?</strong> Press your call bell.</span></p>
    {sentAt && <p className="patient-sent" role="status" ref={sentRef}><Check size={20} /> Sent to your nurse at {sentAt}.</p>}

    <section aria-labelledby="symptom-heading">
      <h2 id="symptom-heading">Tap anything you feel now</h2>
      <div className="symptom-grid">{symptoms.filter((item) => item.group === "main").map((item) =>
        <SymptomCard key={item.id} id={item.id} selected={tapped.includes(item.id)} onToggle={toggle} />)}</div>
      <details className="patient-more">
        <summary>More symptoms {moreCount > 0 && <span>{moreCount} selected</span>}</summary>
        <div className="symptom-grid small">{symptoms.filter((item) => item.group === "more").map((item) =>
          <SymptomCard key={item.id} id={item.id} selected={tapped.includes(item.id)} onToggle={toggle} />)}</div>
      </details>
    </section>

    <section className="patient-words" aria-labelledby="words-heading">
      <h2 id="words-heading">Anything else? Tell us in your own words.</h2>
      <div className="segmented" role="group" aria-label="Language">
        <button type="button" aria-pressed={language === "en"} onClick={() => setLanguage("en")}>English</button>
        <button type="button" aria-pressed={language === "hi"} onClick={() => setLanguage("hi")} lang="hi">हिन्दी</button>
      </div>
      <label className="sr-only" htmlFor="patient-words">Your message</label>
      <textarea id="patient-words" rows={3} maxLength={1000} value={text} lang={language}
        placeholder={language === "hi" ? "उदाहरण: मुझे चक्कर आ रहा है" : "For example: I feel shaky and sweaty"}
        onChange={(event) => { setSentAt(""); setText(event.target.value); }} />
      {sampleNote && <p className="patient-hint">{sampleNote}</p>}
      {language === "en" ? <SpeakButton onHeard={addSpeech} />
        : <p className="patient-hint">Speaking works in English only. You can type in Hindi.</p>}
    </section>

    <section className="patient-questions" aria-label="Optional questions">
      <Choice legend="Did you eat your last meal?" choices={mealChoices} value={ate} onChange={(value) => { setSentAt(""); setAte(value); }} />
      <Choice legend="Who's reporting?" choices={reporterChoices} value={reporter} onChange={(value) => { setSentAt(""); setReporter(value); }} />
    </section>

    <button className="primary patient-send" type="button" disabled={!canSend} onClick={send}><Send size={20} /> Send to your nurse</button>
  </div>;
}

function SymptomCard({ id, selected, onToggle }: { id: SymptomId; selected: boolean; onToggle: (id: SymptomId) => void }) {
  const Icon = icons[id];
  return <button type="button" className="symptom-card" aria-pressed={selected} onClick={() => onToggle(id)}>
    <Icon size={26} /><span>{symptomById[id].label}</span>{selected && <Check className="symptom-check" size={18} />}
  </button>;
}

function Choice<T extends string>({ legend, choices, value, onChange }: {
  legend: string; choices: readonly (readonly [T, string])[]; value: T | null; onChange: (value: T | null) => void;
}) {
  return <fieldset className="patient-choice"><legend>{legend}</legend>
    <div className="segmented">{choices.map(([choice, label]) =>
      <button type="button" key={choice} aria-pressed={value === choice} onClick={() => onChange(value === choice ? null : choice)}>{label}</button>)}</div>
  </fieldset>;
}

function SpeakButton({ onHeard }: { onHeard: (text: string, notes: string[]) => void }) {
  const { patientMode } = useDemo();
  const [state, setState] = useState<"idle" | "starting" | "recording" | "working">("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const recording = useRef<Recording | null>(null);
  const ticker = useRef<number | null>(null);
  const limit = useRef<number | null>(null);

  function clearTimers() {
    if (ticker.current !== null) window.clearInterval(ticker.current);
    if (limit.current !== null) window.clearTimeout(limit.current);
    ticker.current = limit.current = null;
  }

  useEffect(() => () => {
    clearTimers();
    recording.current?.cancel();
  }, []);

  async function start() {
    setError("");
    if (!navigator.mediaDevices?.getUserMedia || typeof AudioWorkletNode === "undefined") {
      setError("Speaking needs a secure page. You can type instead.");
      return;
    }
    setState("starting");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      setState("idle");
      setError("The microphone isn't available. You can type instead.");
      return;
    }
    try {
      recording.current = await startRecording(stream);
    } catch (failure) {
      console.warn("Recording didn't start:", failure);
      setState("idle");
      setError("The recording didn't work. You can type instead.");
      return;
    }
    const mode = patientMode;
    setSeconds(0);
    setState("recording");
    ticker.current = window.setInterval(() => setSeconds((value) => value + 1), 1000);
    limit.current = window.setTimeout(() => void stop(mode), MAX_SECONDS * 1000);
  }

  async function stop(mode = patientMode) {
    const current = recording.current;
    if (!current) return;
    recording.current = null;
    clearTimers();
    setState("working");
    let wav: Blob;
    try {
      wav = await current.stop();
    } catch (failure) {
      console.warn("Recording didn't finish:", failure);
      setError(failure instanceof Error && failure.message === "too short"
        ? "That was too short. Try speaking a little longer." : "The recording didn't work. You can type instead.");
      setState("idle");
      return;
    }
    try {
      const result = await transcribeSpeech(mode, wav);
      onHeard(result.text, result.notes);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "That didn't work. You can type instead.");
    } finally {
      setState("idle");
    }
  }

  return <div className="speak">
    {state === "recording" ? <button type="button" className="secondary speak-button recording" onClick={() => void stop()}>
      <Square size={18} /> Stop ({MAX_SECONDS - seconds}s left)</button>
      : <button type="button" className="secondary speak-button" disabled={state !== "idle"} onClick={() => void start()}>
        {state === "working" ? <><LoaderCircle className="spin" size={18} /> Writing down your words…</>
          : state === "starting" ? <><LoaderCircle className="spin" size={18} /> Starting the microphone…</>
            : <><Mic size={18} /> Speak instead</>}
      </button>}
    {error && <p className="patient-hint warning" role="alert">{error}</p>}
  </div>;
}

// Admin-only panel for checking what the nurse view receives. Patients never see it.
export function PatientReportsPanel() {
  const { reports, patientMode, setPatientMode } = useDemo();
  return <section className="card patient-admin">
    <div className="panel-heading"><h2>Patient view AI</h2>
      <label>Mode <select value={patientMode} onChange={(event) => setPatientMode(event.target.value === "live" ? "live" : "demo")}>
        <option value="demo">Offline demo</option><option value="live">Live Cohere</option>
      </select></label></div>
    <p className="muted">Offline demo makes no Cohere calls and knows only the demo messages. Live needs PATIENT_LIVE_ENABLED=1 and CO_API_KEY on the server.</p>
    <details className="report-list"><summary>Reports sent to the nurse view <span>{reports.length}</span></summary>
      {reports.length === 0 && <p className="muted">No reports yet.</p>}
      {reports.map((report) => <ReportPreview key={report.id} report={report} />)}
    </details>
  </section>;
}

function ReportPreview({ report }: { report: SymptomReport }) {
  const time = new Date(report.time).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
  return <div className="report-preview">
    <p><strong>{time}</strong> · {report.reporter === "family" ? "Family" : report.reporter === "patient" ? "Patient" : "Reporter not given"} · AI {report.ai}</p>
    {report.tapped.length > 0 && <p>Tapped: {report.tapped.map((id) => symptomById[id].term).join(", ")}</p>}
    {report.text && <p className="preserve">Words ({report.text.language === "hi" ? "Hindi" : "English"}, {report.text.input}): “{report.text.original}”
      {report.text.english && report.text.english !== report.text.original && <> → “{report.text.english}”</>}</p>}
    {report.matched.map((item) => <p key={item.symptom}>{symptomById[item.symptom].term}: “{item.quote}” · {item.alsoTapped ? "tapped" : "from their words"}</p>)}
    {report.other.length > 0 && <p>Also mentioned: {report.other.map((item) => `“${item.quote}”`).join(", ")}</p>}
    {report.ateLastMeal && <p>Ate last meal: {report.ateLastMeal}</p>}
    {report.notes?.map((note) => <p className="muted" key={note}>{note}</p>)}
  </div>;
}
