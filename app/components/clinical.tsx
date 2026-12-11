"use client";

import { Activity, CalendarClock, ChevronRight, FlaskConical, MessageCircle, Pill, Send } from "lucide-react";
import { useState } from "react";
import { suggestedQuestions } from "../lib/adapters";
import type { Measurement } from "../lib/contracts";
import { useDemo } from "./demo-state";
import s from "./clinical.module.css";

const panel = `card ${s.panel}`;

export function PatientOverview() {
  const { data: { patient } } = useDemo();
  return <section className={`${panel} ${s.patient}`}>
    <div className={s.identity}>
      <div className={s.avatar} aria-hidden="true">GG</div>
      <div>
        <h2 className={s.name}>{patient.name}</h2>
        <p className={s.meta}>{patient.age === null ? "Age unknown" : `${patient.age} years`} · {patient.sex || "Sex unknown"} · {patient.diagnosis || "Diagnosis unknown"}</p>
      </div>
    </div>
    {patient.history.length > 0 && <div className={s.history}>
      <span className={s.label}>History</span>
      <ul className={s.tags}>{patient.history.map((item) => <li key={item}>{item}</li>)}</ul>
    </div>}
  </section>;
}

export function Measurements({ title, items }: { title: string; items: Measurement[] }) {
  return <details className={`${panel} ${s.disclosureCard} ${s.disclosure}`}>
    <summary className={s.summary}>
      <span className={s.summaryTitle}><ChevronRight size={16} className={s.chevron} aria-hidden="true" /><FlaskConical size={18} aria-hidden="true" /> {title}</span>
      <span className={s.count}>{items.length} results</span>
    </summary>
    {items[0]?.source && <p className={s.source}>{items[0].source}</p>}
    <dl className={s.rows}>{items.map(({ name, value, unit }) =>
      <div className={s.row} key={name}><dt>{name}</dt><dd>{value} <span className={s.unit}>{unit}</span></dd></div>
    )}</dl>
  </details>;
}

export function Medications() {
  const { data } = useDemo();
  return <section className={panel}>
    <h2 className={s.heading}><Pill size={18} aria-hidden="true" /> Medication record</h2>
    <div className={s.block}>
      <h3 className={s.blockTitle}>Hospital administration · hours 0–8</h3>
      {data.hospitalMedications === null ? <p className={s.blockText}>Unknown. The admission note lists medications taken at home.</p>
        : data.hospitalMedications.length ? <ul className={s.adminList}>{data.hospitalMedications.map((item, index) =>
          <li className={s.adminItem} key={`${item.name}-${item.hour}-${index}`}>
            <span className={s.drug}>{item.name}</span>
            <span className={s.adminDetail}>{item.status ?? "Status unknown"}{item.hour != null && ` · hour ${item.hour}`} · {item.schedule ?? "Schedule unknown"}</span>
          </li>)}</ul>
          : <p className={s.blockText}>{data.medicationWindowComplete ? "No administrations documented in this confirmed window." : "No entries recorded. Completeness is unconfirmed."}</p>}
    </div>
    <details className={`${s.disclosure} ${s.nested}`}>
      <summary className={s.summary}>
        <span className={s.summaryTitle}><ChevronRight size={16} className={s.chevron} aria-hidden="true" /> Reported home medications</span>
        <span className={s.count}>{data.patient.homeMedications.length} items</span>
      </summary>
      <dl className={s.rows}>{data.patient.homeMedications.map((item, index) =>
        <div className={s.row} key={`${item.name}-${index}`}><dt>{item.name}</dt><dd>{item.dose} · {item.schedule ?? "Schedule unknown"}</dd></div>)}</dl>
    </details>
  </section>;
}

export function RiskSummary({ audience }: { audience: "doctor" | "nurse" | "patient" }) {
  const { result, stale, pending } = useDemo();
  const plain = audience === "patient";
  const live = result?.mode === "live";
  return <section className={`${panel} ${s.risk}`}>
    <div className={s.headRow}>
      <h2 className={s.heading}><Activity size={18} aria-hidden="true" /> {plain ? "Chance of low blood sugar" : "Hypoglycemia assessment"}</h2>
      <span className={`pill ${s.status} ${live ? "" : s.statusNeutral}`}>{live ? (plain ? "Research estimate" : "Live Stage 1") : result ? "Offline demo" : "Pending assessment"}</span>
    </div>
    {result ? <>
      <p className={s.riskValue}>{(result.probability * 100).toLocaleString("en", { maximumFractionDigits: 4 })}<span className={s.percent}>%</span></p>
      <p className={s.riskCaption}>{plain ? live ? "Research estimate of a low blood sugar reading in the first three days in hospital." : "Example chance of having a low blood sugar reading in the first three days in hospital." : "Probability of serum glucose strictly below 4.0 mmol/L during hours 0–72."}</p>
      {stale && <p className={`warning ${s.alert}`} role="status">{plain ? "Admission information changed since this example was run." : "Stale assessment · admission inputs have changed. Run a new assessment in Doctor view."}</p>}
      {plain ? <p className={s.note}>Ask your care team what your own readings mean. The research prototype cannot tell you what will happen.</p> : <div className={s.detail}>
        <p className={s.source}>{result.source}</p>
        <h3 className={s.subheading}>{live ? "Missing or imputed features" : "Missing inputs"}</h3>
        {result.missingInputs.length ? <ul className={s.missing}>{result.missingInputs.map((input) => <li key={input}>{input}</li>)}</ul> : <p className={s.note}>No missing provisional inputs.</p>}
      </div>}
    </> : <div className={`${s.block} ${s.empty}`} role="status">
      <strong className={s.blockTitle}>{pending ? "Analyzing admission…" : "Assessment unavailable"}</strong>
      <p className={s.blockText}>{plain ? "Your care team can explain your blood sugar checks." : "A doctor can run the assessment from the admission review."}</p>
    </div>}
    {audience === "doctor" && result?.assumptions?.map((item) => <p className={s.note} key={item}>{item}</p>)}
  </section>;
}

export function Observations({ plain = false }: { plain?: boolean }) {
  const { observations, data } = useDemo();
  const entries = plain ? observations.filter((item) => item.glucose !== null) : observations;
  return <section className={panel}>
    <h2 className={s.heading}><CalendarClock size={18} aria-hidden="true" /> {plain ? "Your blood sugar checks" : "Glucose observations"}</h2>
    {data.glucose !== null ? <div className={`${s.reading} ${s.baseline}`}>
      <div className={s.readingText}><strong className={s.readingTitle}>Admission reading</strong><p className={s.readingMeta}>{plain ? "When you arrived" : "Baseline · admission record"}</p></div>
      <p className={s.glucose}>{data.glucose} <span className={s.unit}>mmol/L</span></p>
    </div> : <p className={s.note}>Admission reading unavailable.</p>}
    {!entries.length ? <p className={s.note}>No additional {plain ? "readings" : "bedside observations"} recorded.</p>
      : <ul className={s.readings}>{entries.map((item) => <li className={s.reading} key={item.id}>
        <div className={s.readingText}><strong className={s.readingTitle}>{item.time.replace("T", " · ")}</strong>{!plain && item.note && <p className={s.readingNote}>{item.note}</p>}</div>
        {item.glucose !== null && <p className={s.glucose}>{item.glucose} <span className={s.unit}>mmol/L</span></p>}
      </li>)}</ul>}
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
  return <section className={panel}>
    <div className={s.headRow}>
      <h2 className={s.heading}><MessageCircle size={18} aria-hidden="true" /> {role === "doctor" ? "Cohere assistant" : "Questions about blood sugar"}</h2>
      <span className={`pill ${s.status}`}>Mock replies</span>
    </div>
    <p className={s.lede}>{role === "doctor" ? "Ask about this demo assessment or the inputs it needs." : "Explore common questions and discuss them with your care team."}</p>
    <div className={s.suggestions}>{suggestions.map((question) => <button className={s.suggestion} key={question} type="button" disabled={chat?.pending} onClick={() => send(question)}>{question}</button>)}</div>
    <div className={s.log} aria-live="polite">
      {!chat && <p className={s.note}>Choose a question or type your own.</p>}
      {chat?.messages.map(({ speaker, text }, index) => <div className={`${s.message} ${speaker === "user" ? s.fromUser : s.fromAssistant}`} key={index}>
        <strong className={s.speaker}>{speaker === "user" ? "You" : "Mock assistant"}</strong><p className={s.messageText}>{text}</p>
      </div>)}
      {chat?.pending && <p className={s.note} role="status">Preparing a mock reply…</p>}
      {chat?.error && <p className={`warning ${s.alert}`} role="alert">{chat.error}</p>}
    </div>
    <form className={s.composer} onSubmit={(event) => { event.preventDefault(); send(input); }}>
      <label className="sr-only" htmlFor={`${role}-question`}>Your question</label>
      <input id={`${role}-question`} value={input} onChange={(event) => setInput(event.target.value)} placeholder="Type a question…" />
      <button className={`primary ${s.send}`} disabled={!input.trim() || chat?.pending} aria-label="Send question"><Send size={17} /></button>
    </form>
  </section>;
}
