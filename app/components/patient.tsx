"use client";

import { useEffect, useRef, useState } from "react";
import {
  BatteryLow, BellRing, Brain, Check, ChevronRight, CircleHelp, Droplets, Eye, Frown, Hand, HeartPulse, LoaderCircle,
  MessageSquareOff, Mic, Moon, RotateCw, Send, Square, Utensils, Vibrate, Waves, Zap, type LucideIcon
} from "lucide-react";
import { useDemo } from "./demo-state";
import styles from "./patient.module.css";
import type { SymptomId, SymptomReport } from "../lib/contracts";
import { matchSpokenText, transcribeSpeech } from "../lib/patient-api";
import { patientText, type PatientLanguage, type PatientText } from "../lib/patient-text";
import { symptomById, symptoms } from "../lib/symptoms";
import { startRecording, type Recording } from "../lib/wav";

const icons: Record<SymptomId, LucideIcon> = {
  trembling: Vibrate, sweating: Droplets, palpitations: HeartPulse, hunger: Utensils, confusion: CircleHelp,
  drowsiness: Moon, anxiety: Frown, nausea: Waves, tingling: Hand, "difficulty-concentrating": Brain,
  weakness: BatteryLow, "vision-changes": Eye, "slurred-speech": MessageSquareOff, headache: Zap, dizziness: RotateCw
};
const mealWords = { all: "All", some: "Some", none: "None" } as const;
const hasHindiScript = (text: string) => /[ऀ-ॿ]/.test(text);
const clock = (iso: string) => new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
const MAX_SECONDS = 30;
const MATCH_WAIT_MS = 10_000;
const SENT_MS = 3_000;

// The same check the backend makes: a quote must appear in the words, ignoring case, spacing, and outer punctuation.
function normalize(text: string) {
  return text.toLowerCase().replace(/[‘’]/g, "'").replace(/\s+/g, " ").trim();
}
function quoteInText(quote: string, text: string) {
  const core = normalize(quote).replace(/^[\s.,!?;:"'()]+|[\s.,!?;:"'()]+$/g, "");
  return core.length > 0 && normalize(text).includes(core);
}

export function PatientView() {
  const { submitSymptomReport, patientMode, data } = useDemo();
  const [language, setLanguage] = useState<PatientLanguage>("en");
  const [tapped, setTapped] = useState<SymptomId[]>([]);
  // Cards ticked from the patient's speech, with the quote that ticked each one.
  const [ticked, setTicked] = useState<Partial<Record<SymptomId, string>>>({});
  const [spokenOther, setSpokenOther] = useState<SymptomReport["other"]>([]);
  const [spokenNotes, setSpokenNotes] = useState<string[]>([]);
  // Cards the patient unticked after speech ticked them. Matching after sending never adds them back.
  const [rejected, setRejected] = useState<SymptomId[]>([]);
  const [text, setText] = useState("");
  const [spoken, setSpoken] = useState(false);
  const [edited, setEdited] = useState(false);
  const [speechMatched, setSpeechMatched] = useState(false);
  const [matchFailed, setMatchFailed] = useState(false);
  const [checking, setChecking] = useState(false);
  const [sampleNote, setSampleNote] = useState("");
  const [ate, setAte] = useState<SymptomReport["ateLastMeal"]>(null);
  const [reporter, setReporter] = useState<SymptomReport["reporter"]>(null);
  const [justSent, setJustSent] = useState(false);
  const [announcement, setAnnouncement] = useState("");
  const matchRun = useRef<AbortController | null>(null);
  const sentTimer = useRef<number | null>(null);
  const t = patientText[language];
  const words = text.trim();
  const isTicked = (id: SymptomId) => tapped.includes(id) || ticked[id] !== undefined;
  const chosen = symptoms.filter((item) => isTicked(item.id));
  const canSend = chosen.length > 0 || words.length > 0 || ate !== null;
  const moreCount = chosen.filter((item) => item.group === "more").length;

  useEffect(() => () => {
    matchRun.current?.abort();
    if (sentTimer.current !== null) window.clearTimeout(sentTimer.current);
  }, []);

  function toggle(id: SymptomId) {
    if (isTicked(id)) {
      if (ticked[id] !== undefined) {
        setTicked((previous) => { const next = { ...previous }; delete next[id]; return next; });
        setRejected((previous) => previous.includes(id) ? previous : [...previous, id]);
      }
      setTapped((previous) => previous.filter((item) => item !== id));
    } else {
      setTapped((previous) => [...previous, id]);
      setRejected((previous) => previous.filter((item) => item !== id));
    }
  }

  // Speech arrives in English. Tick the matching cards right away. The patient can untick any of them.
  async function addSpeech(heard: string, notes: string[]) {
    setText((previous) => previous.trim() ? `${previous.trim()} ${heard}` : heard);
    setSpoken(true);
    setSampleNote(notes.length ? "Offline demo: these are sample words, not your recording." : "");
    matchRun.current?.abort();
    const run = new AbortController();
    matchRun.current = run;
    const limit = window.setTimeout(() => run.abort(), MATCH_WAIT_MS);
    setChecking(true);
    try {
      const result = await matchSpokenText(patientMode, heard, reporter, tapped, run.signal);
      if (matchRun.current !== run) return;
      setTicked((previous) => ({ ...previous, ...Object.fromEntries(result.matched.map((item) => [item.symptom, item.quote])) }));
      setRejected((previous) => previous.filter((id) => !result.matched.some((item) => item.symptom === id)));
      setSpokenOther((previous) => [...previous, ...result.other]);
      setSpokenNotes((previous) => [...previous, ...result.notes.filter((note) => !previous.includes(note))]);
      setSpeechMatched(true);
    } catch {
      // Too slow or failed: the cards stay as they are, the words stay in the box, and the words are matched after sending.
      if (matchRun.current === run) setMatchFailed(true);
    } finally {
      window.clearTimeout(limit);
      if (matchRun.current === run) {
        matchRun.current = null;
        setChecking(false);
      }
    }
  }

  function send() {
    if (!canSend || justSent) return;
    matchRun.current?.abort();
    matchRun.current = null;
    setChecking(false);
    // A card speech ticked goes in matched with its quote, if the quote is still in the words. Otherwise the
    // patient kept it without the words, so it counts as tapped.
    const matched: SymptomReport["matched"] = [];
    const taps = new Set(tapped);
    for (const item of symptoms) {
      const quote = ticked[item.id];
      if (quote === undefined) continue;
      if (words && quoteInText(quote, words)) matched.push({ symptom: item.id, quote, alsoTapped: tapped.includes(item.id) });
      else taps.add(item.id);
    }
    const report = submitSymptomReport({
      reporter, ateLastMeal: ate,
      tapped: symptoms.map((item) => item.id).filter((id) => taps.has(id)),
      text: words ? { original: words, language: hasHindiScript(words) ? "hi" : language, input: spoken ? "spoken" : "typed" } : null,
      matched,
      other: spokenOther.filter((item) => quoteInText(item.quote, words)),
      notes: spokenNotes,
      matchAfterSend: !speechMatched || edited || matchFailed,
      rejected
    });
    setAnnouncement(t.sentAt(clock(report.time)));
    setTapped([]);
    setTicked({});
    setSpokenOther([]);
    setSpokenNotes([]);
    setRejected([]);
    setText("");
    setSpoken(false);
    setEdited(false);
    setSpeechMatched(false);
    setMatchFailed(false);
    setSampleNote("");
    setAte(null);
    setReporter(null);
    setJustSent(true);
    if (sentTimer.current !== null) window.clearTimeout(sentTimer.current);
    sentTimer.current = window.setTimeout(() => setJustSent(false), SENT_MS);
  }

  const cards = <div className={styles.section}>
    <div className={styles.grid} role="group" aria-label={t.symptoms}>{symptoms.filter((item) => item.group === "main").map((item) =>
      <SymptomButton key={item.id} id={item.id} text={t} language={language} selected={isTicked(item.id)} onToggle={toggle} />)}</div>
    <details className={styles.more}>
      <summary><ChevronRight className={styles.moreIcon} size={18} aria-hidden />{t.more}
        {moreCount > 0 && <span className={styles.count}>{t.selected(moreCount)}</span>}</summary>
      <div className={`${styles.grid} ${styles.compact}`}>{symptoms.filter((item) => item.group === "more").map((item) =>
        <SymptomButton key={item.id} id={item.id} text={t} language={language} selected={isTicked(item.id)} onToggle={toggle} />)}</div>
    </details>
  </div>;

  const box = <div className={styles.section}>
    <label className="sr-only" htmlFor="patient-words">{t.message}</label>
    <textarea id="patient-words" className={styles.message} rows={3} maxLength={1000} value={text} lang={language}
      placeholder={t.placeholder} onChange={(event) => { setText(event.target.value); setEdited(true); }} />
    {sampleNote && <p className={styles.hint}>{sampleNote}</p>}
  </div>;

  return <div className={styles.screen} lang={language}>
    <header className={styles.header}>
      <p className={styles.hello}>{t.hello(data.patient.name)}</p>
      <h1 className={styles.question}>{t.question}</h1>
    </header>
    <p className={styles.bell} role="note"><BellRing size={20} aria-hidden /><span><strong>{t.emergency}</strong> {t.callBell}</span></p>
    <div className={styles.segmented} role="group" aria-label={t.language}>
      <button type="button" aria-pressed={language === "en"} onClick={() => setLanguage("en")} lang="en">English</button>
      <button type="button" aria-pressed={language === "hi"} onClick={() => setLanguage("hi")} lang="hi">हिन्दी</button>
    </div>

    {/* Speech is English only, since Cohere Transcribe has no Hindi. In Hindi the cards lead, and they work from their pictures. */}
    {language === "en" ? <>
      <SpeakButton text={t} checking={checking} onHeard={addSpeech} />
      {box}
      {cards}
    </> : <>
      {cards}
      {box}
    </>}

    <div className={styles.section}>
      <Choice legend={t.meal} value={ate} onChange={setAte}
        choices={[["all", t.all], ["some", t.some], ["none", t.none]] as const} />
      <Choice legend={t.reporter} value={reporter} onChange={setReporter}
        choices={[["patient", t.me], ["family", t.family]] as const} />
    </div>

    <div className={styles.sendArea}>
      {/* aria-disabled instead of disabled, so keyboard focus stays on Send when the form clears after sending. */}
      <button className={`primary ${styles.send} ${justSent ? styles.sentButton : ""}`} type="button"
        aria-disabled={!canSend || justSent} onClick={send}>
        {justSent ? <><Check size={20} aria-hidden /> {t.sent}</> : <><Send size={20} aria-hidden /> {t.send}</>}
      </button>
      <p className="sr-only" role="status">{announcement}</p>
    </div>
  </div>;
}

function SymptomButton({ id, text, language, selected, onToggle }: {
  id: SymptomId; text: PatientText; language: PatientLanguage; selected: boolean; onToggle: (id: SymptomId) => void;
}) {
  const Icon = icons[id];
  return <button type="button" className={styles.symptom} aria-pressed={selected} onClick={() => onToggle(id)}>
    <Icon size={24} aria-hidden /><span lang={language}>{text.labels?.[id] ?? symptomById[id].label}</span>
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

// One large button that changes with each step, so keyboard focus stays on it from start to finish.
function SpeakButton({ text, checking, onHeard }: { text: PatientText; checking: boolean; onHeard: (words: string, notes: string[]) => void }) {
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
      setState("idle");
      onHeard(result.text, result.notes);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "That didn't work. You can type instead.");
      setState("idle");
    }
  }

  function press() {
    if (state === "idle" && !checking) void start();
    else if (state === "recording") void stop();
  }

  const busy = state === "starting" || state === "working" || (state === "idle" && checking);
  const elapsed = `0:${String(seconds).padStart(2, "0")}`;
  return <div className={styles.voice}>
    <button type="button" className={`primary ${styles.speak} ${state === "recording" ? styles.recording : ""}`}
      aria-disabled={busy} onClick={press}>
      {state === "recording" ? <><Square size={22} aria-hidden /> {text.stop} <span className={styles.timer}>{elapsed}</span>
        <span className="sr-only">{text.recording}</span></>
        : state === "starting" ? <><LoaderCircle className={styles.spin} size={22} aria-hidden /> {text.starting}</>
          : state === "working" ? <><LoaderCircle className={styles.spin} size={22} aria-hidden /> {text.writing}</>
            : checking ? <><LoaderCircle className={styles.spin} size={22} aria-hidden /> {text.checking}</>
              : <><Mic size={22} aria-hidden /> {error ? text.tryAgain : text.speak}</>}
    </button>
    {error && <p className={`${styles.hint} ${styles.error}`} role="alert">{error}</p>}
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
