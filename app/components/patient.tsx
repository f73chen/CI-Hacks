"use client";

import { useEffect, useRef, useState } from "react";
import {
  BatteryLow, BellRing, Brain, Check, ChevronRight, CircleHelp, Droplets, Eye, Frown, Hand, HeartPulse, LoaderCircle,
  MessageSquareOff, Mic, Moon, RotateCw, Send, Square, Utensils, Vibrate, Waves, Zap, type LucideIcon
} from "lucide-react";
import { useDemo } from "./demo-state";
import styles from "./patient.module.css";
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
const reporterChoices = [["patient", "Me"], ["family", "Family member"]] as const;
const mealWords = { all: "All", some: "Some", none: "None" } as const;
const hasHindiScript = (text: string) => /[ऀ-ॿ]/.test(text);
const listFormat = new Intl.ListFormat("en", { type: "conjunction" });
const clock = (iso: string) => new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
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
  const [sent, setSent] = useState<SymptomReport | null>(null);
  const sentRef = useRef<HTMLDivElement>(null);
  const words = text.trim();
  const canSend = tapped.length > 0 || words.length > 0 || ate !== null;
  const moreCount = tapped.filter((id) => symptomById[id].group === "more").length;
  const ready = [
    tapped.length ? `${tapped.length} symptom${tapped.length > 1 ? "s" : ""}` : "",
    words ? "your message" : "",
    ate ? "your meal answer" : ""
  ].filter(Boolean);

  // Send sits at the end of a long screen, so move to the confirmation and let screen readers hear it.
  useEffect(() => {
    if (!sent) return;
    sentRef.current?.scrollIntoView({ block: "center", behavior: "smooth" });
    sentRef.current?.focus({ preventScroll: true });
  }, [sent]);

  function toggle(id: SymptomId) {
    setSent(null);
    setTapped((previous) => previous.includes(id) ? previous.filter((item) => item !== id) : [...previous, id]);
  }

  function addSpeech(heard: string, notes: string[]) {
    setSent(null);
    setText((previous) => previous.trim() ? `${previous.trim()} ${heard}` : heard);
    setSpoken(true);
    setSampleNote(notes.length ? "Offline demo: these are sample words, not your recording." : "");
  }

  function send() {
    if (!canSend) return;
    setSent(submitSymptomReport({
      reporter, ateLastMeal: ate,
      tapped: symptoms.map((item) => item.id).filter((id) => tapped.includes(id)),
      text: words ? { original: words, language: hasHindiScript(words) ? "hi" : language, input: spoken ? "spoken" : "typed" } : null
    }));
    setTapped([]);
    setText("");
    setSpoken(false);
    setSampleNote("");
    setAte(null);
    setReporter(null);
  }

  return <div className={styles.screen}>
    <p className={styles.bell} role="note"><BellRing size={20} aria-hidden /><span><strong>Emergency?</strong> Press your call bell.</span></p>
    {sent && <div className={styles.sent} role="status" tabIndex={-1} ref={sentRef}>
      <Check size={20} aria-hidden />
      <div><strong>Report sent at {clock(sent.time)}</strong><span>{sentSummary(sent)}</span></div>
    </div>}

    <section className={styles.section} aria-labelledby="symptom-heading">
      <div className={styles.heading}><h2 id="symptom-heading">Symptoms</h2><p>Tap all that apply.</p></div>
      <div className={styles.grid}>{symptoms.filter((item) => item.group === "main").map((item) =>
        <SymptomButton key={item.id} id={item.id} selected={tapped.includes(item.id)} onToggle={toggle} />)}</div>
      <details className={styles.more}>
        <summary><ChevronRight className={styles.moreIcon} size={18} aria-hidden />More symptoms {moreCount > 0 && <span className={styles.count}>{moreCount} selected</span>}</summary>
        <div className={`${styles.grid} ${styles.compact}`}>{symptoms.filter((item) => item.group === "more").map((item) =>
          <SymptomButton key={item.id} id={item.id} selected={tapped.includes(item.id)} onToggle={toggle} />)}</div>
      </details>
    </section>

    <section className={styles.section} aria-labelledby="words-heading">
      <div className={styles.heading}><h2 id="words-heading">Anything else?</h2><p>Type or speak in your own words.</p></div>
      <div className={styles.field}>
        <span className={styles.label} id="language-label">Language</span>
        <div className={styles.segmented} role="group" aria-labelledby="language-label">
          <button type="button" aria-pressed={language === "en"} onClick={() => setLanguage("en")}>English</button>
          <button type="button" aria-pressed={language === "hi"} onClick={() => setLanguage("hi")} lang="hi">हिन्दी</button>
        </div>
      </div>
      <label className="sr-only" htmlFor="patient-words">Your message</label>
      <textarea id="patient-words" className={styles.message} rows={3} maxLength={1000} value={text} lang={language}
        placeholder={language === "hi" ? "उदाहरण: मुझे चक्कर आ रहा है" : "For example: I feel shaky and sweaty"}
        onChange={(event) => { setSent(null); setText(event.target.value); }} />
      {sampleNote && <p className={styles.hint}>{sampleNote}</p>}
      {language === "en" ? <SpeakButton onHeard={addSpeech} />
        : <p className={styles.hint}>Speaking works in English only. You can type in Hindi.</p>}
    </section>

    <section className={styles.section} aria-labelledby="questions-heading">
      <div className={styles.heading}><h2 id="questions-heading">Two quick questions</h2><p>Optional.</p></div>
      <Choice legend="Did you eat your last meal?" choices={mealChoices} value={ate} onChange={(value) => { setSent(null); setAte(value); }} />
      <Choice legend="Who is reporting?" choices={reporterChoices} value={reporter} onChange={(value) => { setSent(null); setReporter(value); }} />
    </section>

    <div className={styles.sendArea}>
      <p className={styles.hint} aria-live="polite">{ready.length ? `Ready to send ${listFormat.format(ready)}.`
        : "Tap a symptom, add a message, or answer the meal question to send a report."}</p>
      <button className={`primary ${styles.send}`} type="button" disabled={!canSend} onClick={send}>
        <Send size={20} aria-hidden /> Send to your nurse
      </button>
    </div>
  </div>;
}

function sentSummary(report: SymptomReport) {
  const parts = report.tapped.map((id) => symptomById[id].label);
  if (report.text) parts.push("your message");
  if (report.ateLastMeal) parts.push(`last meal: ${mealWords[report.ateLastMeal].toLowerCase()}`);
  return `It included ${listFormat.format(parts)}.`;
}

function SymptomButton({ id, selected, onToggle }: { id: SymptomId; selected: boolean; onToggle: (id: SymptomId) => void }) {
  const Icon = icons[id];
  return <button type="button" className={styles.symptom} aria-pressed={selected} onClick={() => onToggle(id)}>
    <Icon size={24} aria-hidden /><span>{symptomById[id].label}</span>
    {selected && <Check className={styles.check} size={18} aria-hidden />}
  </button>;
}

function Choice<T extends string>({ legend, choices, value, onChange }: {
  legend: string; choices: readonly (readonly [T, string])[]; value: T | null; onChange: (value: T | null) => void;
}) {
  return <fieldset className={styles.choice}><legend>{legend}</legend>
    <div className={styles.segmented}>{choices.map(([choice, label]) =>
      <button type="button" key={choice} aria-pressed={value === choice} onClick={() => onChange(value === choice ? null : choice)}>{label}</button>)}</div>
  </fieldset>;
}

function micError(failure: unknown) {
  const name = failure instanceof DOMException ? failure.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "Microphone access is blocked. Allow it in your browser, or type instead.";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "No microphone was found. You can type instead.";
  return "The microphone didn't start. You can type instead.";
}

// One button that changes with each step, so keyboard focus stays on it from start to finish.
function SpeakButton({ onHeard }: { onHeard: (text: string, notes: string[]) => void }) {
  const { patientMode } = useDemo();
  const [state, setState] = useState<"idle" | "starting" | "recording" | "working">("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const [added, setAdded] = useState(false);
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
    setAdded(false);
    if (!navigator.mediaDevices?.getUserMedia || typeof AudioWorkletNode === "undefined") {
      setError("Speaking needs a secure page. You can type instead.");
      return;
    }
    setState("starting");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (failure) {
      setState("idle");
      setError(micError(failure));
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
        ? "That was too short. Try again and speak a little longer." : "The recording didn't work. You can type instead.");
      setState("idle");
      return;
    }
    try {
      const result = await transcribeSpeech(mode, wav);
      onHeard(result.text, result.notes);
      setAdded(true);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "That didn't work. You can type instead.");
    } finally {
      setState("idle");
    }
  }

  function press() {
    if (state === "idle") void start();
    else if (state === "recording") void stop();
  }

  const busy = state === "starting" || state === "working";
  const elapsed = `0:${String(seconds).padStart(2, "0")}`;
  return <div className={styles.voice}>
    <button type="button" className={`secondary ${styles.voiceButton} ${state === "recording" ? styles.recording : ""}`}
      aria-disabled={busy} onClick={press}>
      {state === "recording" ? <><Square size={18} aria-hidden /> Stop recording</>
        : state === "starting" ? <><LoaderCircle className={styles.spin} size={18} aria-hidden /> Starting the microphone…</>
          : state === "working" ? <><LoaderCircle className={styles.spin} size={18} aria-hidden /> Writing down your words…</>
            : <><Mic size={18} aria-hidden /> {error ? "Try again" : "Speak instead"}</>}
    </button>
    {error ? <p className={`${styles.hint} ${styles.error}`} role="alert">{error}</p>
      : <p className={styles.voiceStatus} role="status">
        {state === "recording" ? <><span className={styles.dot} aria-hidden /> Recording {elapsed} of 0:30</>
          : added ? "Your words are in the box. Check them before sending." : ""}
      </p>}
  </div>;
}

// Admin-only panel for checking what the nurse view receives. Patients never see it.
export function PatientReportsPanel() {
  const { reports, patientMode, setPatientMode } = useDemo();
  return <section className={`card ${styles.admin}`} aria-labelledby="patient-reports-heading">
    <div className={styles.adminHead}>
      <div>
        <h2 id="patient-reports-heading">Patient reports</h2>
        <p>What the nurse view receives. Offline demo makes no Cohere calls. Live needs PATIENT_LIVE_ENABLED=1 and CO_API_KEY on the server.</p>
      </div>
      <label className={styles.modeLabel}>AI mode
        <select value={patientMode} onChange={(event) => setPatientMode(event.target.value === "live" ? "live" : "demo")}>
          <option value="demo">Offline demo</option><option value="live">Live Cohere</option>
        </select>
      </label>
    </div>
    {reports.length === 0 ? <p className={styles.empty}>No reports yet. Reports sent from the Patient view appear here.</p>
      : <ul className={styles.reportList}>{reports.map((report) => <li key={report.id}><ReportRow report={report} /></li>)}</ul>}
  </section>;
}

function reportStatus(report: SymptomReport): { label: string; tone: "neutral" | "ok" | "warnTone" } {
  if (!report.text) return { label: "Taps only", tone: "neutral" };
  if (report.ai === "pending") return { label: "Matching words…", tone: "neutral" };
  if (report.ai === "failed") return { label: "AI step failed", tone: "warnTone" };
  return { label: report.matched.length ? `${report.matched.length} matched` : "No matches", tone: "ok" };
}

function ReportRow({ report }: { report: SymptomReport }) {
  const status = reportStatus(report);
  const ids = [...new Set([...report.tapped, ...report.matched.map((item) => item.symptom)])];
  const reporter = report.reporter === "family" ? "Family member" : report.reporter === "patient" ? "Patient" : "Not given";
  const what = ids.length ? ids.map((id) => symptomById[id].term).join(", ")
    : report.text ? "Message only" : report.ateLastMeal ? `Last meal: ${mealWords[report.ateLastMeal].toLowerCase()}` : "No symptoms";
  return <details className={styles.report}>
    <summary>
      <ChevronRight className={styles.chevron} size={16} aria-hidden />
      <span className={styles.time}>{clock(report.time)}</span>
      <span className={styles.who}>{reporter}</span>
      <span className={styles.what}>{what}</span>
      <span className={`${styles.status} ${styles[status.tone]}`}>{status.label}</span>
    </summary>
    <dl className={styles.detail}>
      {report.tapped.length > 0 && <div><dt>Tapped</dt><dd>{report.tapped.map((id) => symptomById[id].term).join(", ")}</dd></div>}
      {report.text && <div><dt>Their words</dt><dd>“{report.text.original}” <span className={styles.muted}>
        ({report.text.language === "hi" ? "Hindi" : "English"}, {report.text.input})</span></dd></div>}
      {report.text?.english && report.text.english !== report.text.original &&
        <div><dt>In English</dt><dd>“{report.text.english}”</dd></div>}
      {report.matched.length > 0 && <div><dt>Matched</dt><dd><ul>{report.matched.map((item) =>
        <li key={item.symptom}>{symptomById[item.symptom].term}: “{item.quote}”{item.alsoTapped ? " (also tapped)" : ""}</li>)}</ul></dd></div>}
      {report.other.length > 0 && <div><dt>Also mentioned</dt><dd>{report.other.map((item) => `“${item.quote}”`).join(", ")}</dd></div>}
      {report.ateLastMeal && <div><dt>Last meal</dt><dd>{mealWords[report.ateLastMeal]}</dd></div>}
      <div><dt>Reporter</dt><dd>{reporter}</dd></div>
      {report.notes?.length ? <div><dt>Notes</dt><dd><ul>{report.notes.map((note) => <li key={note}>{note}</li>)}</ul></dd></div> : null}
    </dl>
  </details>;
}
