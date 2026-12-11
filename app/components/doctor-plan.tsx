"use client";

import { useState } from "react";
import { ArrowDown, ArrowRight, ArrowUp } from "lucide-react";
import { useDemo } from "./demo-state";
import styles from "./doctor-plan.module.css";
import type { HomeMed, NoteFacts, NoteReading, Plan } from "../lib/contracts";

const sources = { fixture: "Saved example", saved: "Saved result", live: "Read by Cohere" };
const medFlags = ["med_insulin", "med_sulfonylurea"];
const canCauseLow = ["insulin_basal", "insulin_other", "sulfonylurea"];

// Where the current doctor view runs: glycoguard-issue-pack/server.py, which serves the plan flow with
// medicine suggestions, guideline sources and Sign. Set NEXT_PUBLIC_DOCTOR_VIEW_URL to its address
// (a hosted copy, or another port), or to "off" to show the older note-and-risk screen below instead.
const doctorView = process.env.NEXT_PUBLIC_DOCTOR_VIEW_URL ?? "http://localhost:8000/";

// The doctor's screen. One doctor view for the whole product: this page shows the plan server's.
export function Doctor() {
  if (doctorView === "off") return <NoteAndRisk />;
  const local = doctorView.startsWith("http://localhost") || doctorView.startsWith("http://127.0.0.1");
  return <div className={styles.wrap}>
    {local && <p className={styles.where}>Doctor view from the plan server at {doctorView}. If it is blank, start it with <code>python server.py</code> in
      glycoguard-issue-pack. <a href={doctorView} target="_blank" rel="noreferrer">Open in its own tab</a></p>}
    <iframe className={styles.frame} title="Doctor admission plan" src={`${doctorView}${doctorView.includes("?") ? "&" : "?"}embed=1`} />
  </div>;
}

// The earlier screen in the plan flow (issue pack D2): read the note, then the risk. Kept for NEXT_PUBLIC_DOCTOR_VIEW_URL=off.
function NoteAndRisk() {
  const { note, setNote, readNote, reading, plan, planError, noteChanged, noteStatus: { pending, error } } = useDemo();
  const [showNote, setShowNote] = useState(false);
  const facts = reading?.extraction.facts;
  const meds = reading?.extraction.home_meds ?? [];
  const lead = facts && openingLine(facts, meds);

  return <div className="dv">
    <header className="dv-head">
      <div className="dv-title">
        <p className="eyebrow">Doctor · admission plan</p>
        <h1>{plan ? [plan.patient.name, plan.patient.age].filter(Boolean).join(", ") + (plan.patient.bed ? ` · Bed ${plan.patient.bed}` : "") : "Admission note"}</h1>
        {facts && <p className="dv-sub">{summary(facts)}</p>}
      </div>
      <div className="dv-steps">
        <span className="on">1 {reading ? "Note read" : "Read the note"}</span>
        <ArrowRight size={18} aria-hidden="true" />
        <span className={reading ? "on" : undefined}>2 Review</span>
        {reading && <button className="dv-quiet" aria-expanded={showNote} onClick={() => setShowNote(!showNote)}>{showNote ? "Hide the note" : "View the note"}</button>}
      </div>
    </header>

    {(!reading || showNote) && <form className="dv-card dv-note" onSubmit={(event) => { event.preventDefault(); void readNote(); }}>
      <textarea aria-label="Admission note" rows={reading ? 8 : 16} maxLength={20000} value={note} disabled={pending}
        onChange={(event) => setNote(event.target.value)} />
      <div className="dv-note-foot">
        <button className="dv-go" disabled={pending || !note.trim()}>{pending ? "Reading…" : reading ? "Read again" : "Read note"}</button>
        {pending && <span className={`dv-muted ${styles.late}`} role="status">A new note can take a minute.</span>}
        {noteChanged && !pending && <span className="dv-muted" role="status">The note changed. Read it again.</span>}
      </div>
      {error && <p className="dv-notice" role="alert">{error}</p>}
    </form>}

    {reading && <>
      {lead && <p className="dv-lead">{lead}</p>}
      {reading.meta.fallback && <p className="dv-notice" role="status">{reading.meta.fallback} Showing the saved result.</p>}
      <div className="dv-pair">
        {plan ? <RiskCard plan={plan} onInsulin={reading.extraction.inputs.med_insulin === 1} />
          : <section className="dv-card"><h2 className="dv-label">Risk of a low in 72 hours</h2><p className="dv-notice" role="alert">{planError}</p></section>}
        <InputsCard reading={reading} />
      </div>
      <section className="dv-meds">
        <h2>Home diabetes medicines</h2>
        {meds.length ? meds.map((med) => <div className="dv-med" key={med.drug} title={reading.meta.quotes[`med:${med.drug}`]}>
          <strong>{med.drug}</strong><span>{[med.dose, med.frequency].filter(Boolean).join(" ")}</span>
        </div>) : <p className="dv-muted">None in the note.</p>}
      </section>
    </>}
  </div>;
}

function RiskCard({ plan: { risk }, onInsulin }: { plan: Plan; onInsulin: boolean }) {
  return <section className="dv-card">
    <div className="dv-card-head">
      <h2 className="dv-label">Risk of a low in 72 hours</h2>
      <span className={`dv-tier ${risk.tier}`}>{risk.tier === "high" ? "High" : "Routine"}</span>
    </div>
    <div className="dv-risk"><strong>{percent(risk.probability)}</strong><span>{risk.times_ward_average.toFixed(1)} times the ward average</span></div>
    <h3>What moved the score most</h3>
    <ul className="dv-reasons">{risk.reasons.map((reason) => <li key={reason.label} className={reason.direction}>
      {reason.direction === "raises" ? <ArrowUp size={16} aria-hidden="true" /> : <ArrowDown size={16} aria-hidden="true" />}
      <span>{reason.label}<span className="sr-only"> {reason.direction} the risk</span></span>
    </li>)}</ul>
    {onInsulin && <div className="dv-whatif">
      <dl>
        <dt>Insulin continued</dt><dd>{percent(risk.insulin_what_if.continued)}</dd>
        <dt>Insulin held</dt><dd>{percent(risk.insulin_what_if.held)}</dd>
      </dl>
      <p className="dv-muted">What similar patients showed, not a promise.</p>
    </div>}
    {risk.imputed.length > 0 && <p className="dv-muted">Typical value used: {risk.imputed.join(", ")}.</p>}
  </section>;
}

function InputsCard({ reading: { extraction: { inputs }, meta, labels, units } }: { reading: NoteReading }) {
  const names = Object.keys(inputs).filter((name) => !medFlags.includes(name));
  return <section className="dv-card">
    <div className="dv-card-head">
      <h2 className="dv-label">Read from the note</h2>
      <span className="dv-muted" title={`${meta.seconds} s`}>{sources[meta.source]}</span>
    </div>
    <dl className="dv-inputs">
      {names.map((name) => <div key={name} className={inputs[name] === null ? "absent" : undefined} title={meta.quotes[name]}>
        <dt>{labels[name] ?? name}</dt><dd>{show(inputs[name], units[name])}</dd>
      </div>)}
      {medFlags.map((name) => <div key={name}><dt>{labels[name] ?? name}</dt><dd>{inputs[name] ? "Yes" : "No"}</dd></div>)}
    </dl>
    {meta.flags.map((flag) => <p className="dv-muted" key={flag}>{flag}</p>)}
  </section>;
}

// Built from extracted facts only, so it never says more than the note does.
function openingLine(facts: NoteFacts, meds: HomeMed[]) {
  const changed = [facts.aki && "kidneys worse", facts.eating_less && "eating less"].filter(Boolean).join(" and ");
  const drug = meds.find((med) => canCauseLow.includes(med.cls));
  if (!changed || !drug) return null;
  return `${changed[0].toUpperCase()}${changed.slice(1)}. Still on ${[drug.drug, drug.dose, drug.frequency].filter(Boolean).join(" ")}.`;
}

function summary(facts: NoteFacts) {
  return [facts.diabetes_type && `Type ${facts.diabetes_type} diabetes`, facts.egfr !== null && `eGFR ${facts.egfr}`,
    facts.aki && "Acute kidney injury", facts.acutely_ill && "Acutely ill"].filter(Boolean).map((part) => `${part}.`).join(" ");
}

function percent(value: number) {
  return `${(value * 100).toFixed(1)}%`;
}

function show(value: number | string | null, unit?: string) {
  if (value === null) return "—";
  if (typeof value === "string") return value[0].toUpperCase() + value.slice(1);
  if (!unit || unit === "years") return String(value);
  return unit === "%" || unit.startsWith("/") ? `${value}${unit}` : `${value} ${unit}`;
}
