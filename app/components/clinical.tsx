"use client";

import { Activity, CalendarClock, FlaskConical, MessageCircle, Pill, Send } from "lucide-react";
import { useState } from "react";
import { suggestedQuestions } from "../lib/adapters";
import type { Measurement } from "../lib/contracts";
import { useDemo } from "./demo-state";

export function PatientOverview() {
  const { data: { patient } } = useDemo();
  return <section className="card patient-card">
    <div className="case-person"><div className="avatar">GG</div><div>
      <h2>{patient.name}</h2><p>{patient.age === null ? "Age unknown" : `${patient.age} years`} · {patient.sex || "Sex unknown"} · {patient.diagnosis || "Diagnosis unknown"}</p>
    </div></div>
    <div className="tags">{patient.history.map((item) => <span key={item}>{item}</span>)}</div>
  </section>;
}

export function Measurements({ title, items }: { title: string; items: Measurement[] }) {
  return <details className="card disclosure"><summary><FlaskConical size={18} /> {title} <span>{items.length} results</span></summary>
    <p className="muted">{items[0]?.source}</p>
    <dl className="measurements">{items.map(({ name, value, unit }) =>
      <div key={name}><dt>{name}</dt><dd>{value} {unit}</dd></div>
    )}</dl>
  </details>;
}

export function Medications() {
  const { data } = useDemo();
  return <section className="card">
    <h2 className="icon-heading"><Pill size={19} /> Medication record</h2>
    <div className="soft"><strong>Hospital administration · hours 0–8</strong>
      {data.hospitalMedications === null ? <p>Unknown. The admission note lists medications taken at home.</p>
        : data.hospitalMedications.length ? <ul>{data.hospitalMedications.map((item, index) =>
          <li key={`${item.name}-${item.hour}-${index}`}>{item.name} · {item.status ?? "Status unknown"}{item.hour != null && ` · hour ${item.hour}`} · {item.schedule ?? "Schedule unknown"}</li>)}</ul>
          : <p>{data.medicationWindowComplete ? "No administrations documented in this confirmed window." : "No entries recorded. Completeness is unconfirmed."}</p>}
    </div>
    <details className="med-list"><summary>Reported home medications <span>{data.patient.homeMedications.length} items</span></summary>
      <dl className="measurements">{data.patient.homeMedications.map((item, index) =>
        <div key={`${item.name}-${index}`}><dt>{item.name}</dt><dd>{item.dose} · {item.schedule ?? "Schedule unknown"}</dd></div>)}</dl>
    </details>
  </section>;
}

export function RiskSummary({ audience }: { audience: "doctor" | "nurse" | "patient" }) {
  const { result, stale, pending } = useDemo();
  const plain = audience === "patient";
  return <section className={plain ? "card patient-risk" : "card risk-card"}>
    <div className="panel-heading"><h2 className="icon-heading"><Activity size={19} /> {plain ? "Chance of low blood sugar" : "Hypoglycemia assessment"}</h2>
      <span className="pill">{result?.mode === "live" ? (plain ? "Research estimate" : "Live Stage 1") : result ? "Offline demo" : "Pending assessment"}</span></div>
    {result ? <>
      <div className="risk-value">{(result.probability * 100).toLocaleString("en", { maximumFractionDigits: 4 })}%</div>
      <p>{plain ? result.mode === "live" ? "Research estimate of a low blood sugar reading in the first three days in hospital." : "Example chance of having a low blood sugar reading in the first three days in hospital." : "Probability of serum glucose strictly below 4.0 mmol/L during hours 0–72."}</p>
      {stale && <p className="warning" role="status">{plain ? "Admission information changed since this example was run." : "Stale assessment · admission inputs have changed. Run a new assessment in Doctor view."}</p>}
      {plain ? <p className="muted">Ask your care team what your own readings mean. The research prototype cannot tell you what will happen.</p> : <>
        <p className="source">{result.source}</p>
        <h3>{result.mode === "live" ? "Missing or imputed features" : "Missing inputs"}</h3>
        {result.missingInputs.length ? <ul className="missing">{result.missingInputs.map((input) => <li key={input}>{input}</li>)}</ul> : <p>No missing provisional inputs.</p>}
      </>}
    </> : <div className="soft empty-risk" role="status">
      <strong>{pending ? "Analyzing admission…" : "Assessment unavailable"}</strong>
      <p>{plain ? "Your care team can explain your blood sugar checks." : "A doctor can run the assessment from the admission review."}</p>
    </div>}
    {audience === "doctor" && result?.assumptions?.map((item) => <p className="muted" key={item}>{item}</p>)}
  </section>;
}

export function Observations({ plain = false }: { plain?: boolean }) {
  const { observations, data } = useDemo();
  const entries = plain ? observations.filter((item) => item.glucose !== null) : observations;
  return <section className="card">
    <h2 className="icon-heading"><CalendarClock size={19} /> {plain ? "Your blood sugar checks" : "Glucose observations"}</h2>
    {data.glucose !== null ? <div className="reading"><div><strong>Admission reading</strong><p>{plain ? "When you arrived" : "Baseline · admission record"}</p></div><b>{data.glucose} <small>mmol/L</small></b></div>
      : <p className="muted">Admission reading unavailable.</p>}
    {!entries.length && <p className="muted">No additional {plain ? "readings" : "bedside observations"} recorded.</p>}
    {entries.map((item) => <div className="reading" key={item.id}>
      <div><strong>{item.time.replace("T", " · ")}</strong>{!plain && item.note && <p className="preserve">{item.note}</p>}</div>
      {item.glucose !== null && <b>{item.glucose} <small>mmol/L</small></b>}
    </div>)}
  </section>;
}

export function Assistant({ role }: { role: "doctor" | "patient" }) {
  const { chats, ask, loaded } = useDemo();
  const [input, setInput] = useState("");
  const chat = chats[role];
  const suggestions = suggestedQuestions[role];
  function send(question: string) {
    if (!question.trim() || chat?.pending || !loaded) return;
    setInput("");
    void ask(role, question.trim());
  }
  return <section className="card assistant">
    <div className="panel-heading"><h2 className="icon-heading"><MessageCircle size={19} /> {role === "doctor" ? "Cohere assistant" : "Questions about blood sugar"}</h2><span className="pill">Mock replies</span></div>
    <p className="muted">{role === "doctor" ? "Ask about this demo assessment or the inputs it needs." : "Explore common questions and discuss them with your care team."}</p>
    <div className="suggestions">{suggestions.map((question) => <button key={question} type="button" disabled={chat?.pending} onClick={() => send(question)}>{question}</button>)}</div>
    <div className="chat-log" aria-live="polite">
      {!chat && <p className="muted">Choose a question or type your own.</p>}
      {chat?.messages.map(({ speaker, text }, index) => <div className={`message ${speaker}`} key={index}><strong>{speaker === "user" ? "You" : "Mock assistant"}</strong><p>{text}</p></div>)}
      {chat?.pending && <p role="status">Preparing a mock reply…</p>}
      {chat?.error && <p className="warning" role="alert">{chat.error}</p>}
    </div>
    <form className="chat-form" onSubmit={(event) => { event.preventDefault(); send(input); }}>
      <label className="sr-only" htmlFor={`${role}-question`}>Your question</label>
      <input id={`${role}-question`} value={input} onChange={(event) => setInput(event.target.value)} placeholder="Type a question…" />
      <button className="primary" disabled={!input.trim() || chat?.pending} aria-label="Send question"><Send size={17} /></button>
    </form>
  </section>;
}
