"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight, ClipboardList, Plus } from "lucide-react";
import { Assistant, Measurements, Medications, Observations, PatientOverview, RiskSummary } from "./clinical";
import { useDemo } from "./demo-state";
import { patient } from "../lib/fixture";

export function Doctor() {
  const { data, setData, analyze, pending, error } = useDemo();
  return <>
    <PatientOverview />
    <div className="clinical-grid">
      <div className="stack">
        <section className="card">
          <h2 className="icon-heading"><ClipboardList size={19} /> Admission inputs</h2>
          <form className="stack form" onSubmit={(event) => { event.preventDefault(); void analyze(); }}>
            <label>Admission note<textarea rows={5} value={data.note} onChange={(event) => setData({ ...data, note: event.target.value })} /></label>
            <label>Admission glucose (mmol/L)<input type="number" min="0.01" step="any" value={data.glucose ?? ""} onChange={(event) => setData({ ...data, glucose: event.target.valueAsNumber || null })} /></label>
            <div><button className="primary" disabled={pending}>{pending ? "Analyzing…" : "Analyze patient"} <ArrowRight size={17} /></button></div>
            {error && <p className="warning" role="alert">{error}</p>}
          </form>
        </section>
        <Measurements title="Initial labs" items={patient.labs} />
        <Measurements title="Initial vitals" items={patient.vitals} />
        <Medications />
        <Observations />
      </div>
      <div className="stack"><RiskSummary audience="doctor" /><Assistant role="doctor" /></div>
    </div>
  </>;
}

export function Nurse() {
  const { addObservation } = useDemo();
  const [feedback, setFeedback] = useState("");
  function record(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const glucose = String(fields.get("glucose"));
    const note = String(fields.get("note")).trim();
    if (!glucose && !note) {
      setFeedback("Enter a glucose reading or a nursing note.");
      return;
    }
    addObservation({ id: crypto.randomUUID(), glucose: glucose ? Number(glucose) : null, unit: "mmol/L", time: String(fields.get("time")), note });
    form.reset();
    setFeedback("Synthetic observation recorded.");
  }
  return <>
    <PatientOverview />
    <div className="clinical-grid">
      <div className="stack">
        <section className="card">
          <h2 className="icon-heading"><Plus size={19} /> Record observation</h2>
          <p className="muted">Bedside entries update the shared record. The admission assessment uses its original inputs.</p>
          <form className="stack form" onSubmit={record}>
            <div className="form-row">
              <label>Glucose (mmol/L)<input name="glucose" type="number" min="0.01" step="any" placeholder="Optional" /></label>
              <label>Observed at<input name="time" type="datetime-local" required /></label>
            </div>
            <label>Nursing note<textarea name="note" rows={3} placeholder="Add a synthetic bedside note…" /></label>
            <div><button className="primary"><Plus size={17} /> Record observation</button></div>
            {feedback && <p role="status">{feedback}</p>}
          </form>
        </section>
        <Observations />
      </div>
      <div className="stack"><RiskSummary audience="nurse" /><Medications /></div>
    </div>
  </>;
}

export function PatientView() {
  return <div className="patient-layout stack">
    <section className="case-banner"><div className="case-person"><div className="avatar">GG</div><div>
      <h2>Hello, {patient.name}</h2><p>You’re in hospital because your heart is having trouble pumping blood. Your team is also keeping an eye on your blood sugar.</p>
    </div></div></section>
    <RiskSummary audience="patient" />
    <Observations plain />
    <Assistant role="patient" />
  </div>;
}
