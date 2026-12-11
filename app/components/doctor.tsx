"use client";

import { useState } from "react";
import { ArrowRight, ClipboardList, FileText, Pill } from "lucide-react";
import { Observations, PatientOverview, RiskSummary } from "./clinical";
import { useDemo } from "./demo-state";
import type { DoctorIntake, Medication, ReviewItem } from "../lib/contracts";

const stages = {
  intake: "Validate intake", model: "Predict risk", retrieval: "Retrieve guidelines",
  reasoning: "Draft proposal", review: "Physician review"
};

export function Doctor() {
  const { data, setData, pending, analyze, error, mode, setMode, progress, stale, report, evidence } = useDemo();
  const steps = Object.entries(stages);
  const current = steps.findIndex(([key]) => key === progress);

  return <>
    <PatientOverview />
    <form className="card doctor-intake" onSubmit={(event) => { event.preventDefault(); void analyze(); }}>
      <div className="panel-heading"><h2 className="icon-heading"><ClipboardList size={20} /> Admission intake</h2>
        <span className="pill">{mode === "demo" ? "Offline demo" : "Live analysis selected"}</span></div>
      <fieldset className="stack form" disabled={pending}>
        <label>Analysis mode<select value={mode} onChange={(e) => setMode(e.target.value === "live" ? "live" : "demo")}>
          <option value="demo">Offline demo · illustrative score and scripted draft</option>
          <option value="live">Live Stage 1 + Cohere · requires approved setup</option>
        </select></label>
        <IntakeFields data={data} change={setData} />
        <div><button className="primary">{pending ? "Analysis in progress…" : "Analyze & review medications"} <ArrowRight size={17} /></button></div>
      </fieldset>
      {progress && <ol className="workflow-steps" aria-label="Analysis progress" aria-live="polite">
        {steps.map(([key, label], index) => <li key={key} aria-current={key === progress ? "step" : undefined}
          className={index < current || progress === "review" ? "complete" : key === progress ? "current" : ""}>
          {index < current || progress === "review" ? "✓ " : ""}{label}{key === progress && error ? " · stopped" : ""}
        </li>)}
      </ol>}
      {error && <p className="warning" role="alert">{error}</p>}
      {progress === "review" && <a className="review-jump" href="#physician-review">Open physician review <ArrowRight size={16} /></a>}
    </form>
    <div className="clinical-grid doctor-results">
      <div className="stack">
        <RiskSummary audience="doctor" />
        <Observations />
      </div>
      <div className="stack">
        <section className="card">
          <h2 className="icon-heading"><FileText size={19} /> Guideline evidence</h2>
          <p className="muted">{evidence.length ? "Source-linked summaries of Diabetes Canada passages." : "Retrieved evidence will appear here after scoring."}</p>
          {evidence.map((p) => <details key={p.id} className="evidence-row">
            <summary id={p.id}>Ch. {p.chapter} · {p.section} <span>{p.id}</span></summary>
            <p>{p.excerpt}</p><a href={p.url} target="_blank" rel="noreferrer">{p.title} ({p.update}) ↗</a>
          </details>)}
        </section>
      </div>
    </div>
    {report && <MedicationReview key={JSON.stringify(report)} disabled={stale || pending} />}
  </>;
}

function IntakeFields({ data, change }: { data: DoctorIntake; change: (value: DoctorIntake) => void }) {
  const { patient } = data;
  const updatePatient = (partial: Partial<DoctorIntake["patient"]>) => change({ ...data, patient: { ...patient, ...partial } });
  return <>
    <div className="form-row">
      <label>Age (years)<input type="number" min="0" max="130" value={patient.age ?? ""}
        onChange={(e) => updatePatient({ age: e.target.value === "" ? null : e.target.valueAsNumber })} /></label>
      <label>Sex as documented<input maxLength={180} value={patient.sex} onChange={(e) => updatePatient({ sex: e.target.value })} /></label>
    </div>
    <label>Admission diagnosis<input maxLength={180} value={patient.diagnosis} onChange={(e) => updatePatient({ diagnosis: e.target.value })} /></label>
    <label>History (one entry per line)<textarea rows={4} value={patient.history.join("\n")}
      onChange={(e) => updatePatient({ history: e.target.value.split("\n") })} /></label>
    <label>Admission note<textarea rows={4} maxLength={8000} value={data.note} onChange={(e) => change({ ...data, note: e.target.value })} /></label>
    <label>Admission glucose (mmol/L)<input type="number" min="0.01" max="1000" step="any" value={data.glucose ?? ""}
      onChange={(e) => change({ ...data, glucose: e.target.value === "" ? null : e.target.valueAsNumber })} /></label>
    <p className="muted">Admission glucose starts with the organizer’s synthetic lab value. Blank values remain unknown.</p>
    {(["labs", "vitals"] as const).map((group) => <details key={group} className="intake-group">
      <summary>Initial {group} <span>{patient[group].filter((m) => m.value.trim()).length} documented</span></summary>
      <div className="editable-grid">
        {patient[group].map((m, index) => <label key={m.name}>{m.name} ({m.unit})
          <input value={m.value} placeholder="Unknown" maxLength={120} onChange={(e) => updatePatient({
            [group]: patient[group].map((entry, i) => i === index ? { ...entry, value: e.target.value, source: "Clinician-entered synthetic intake" } : entry)
          })} /><small className="muted">{m.source}</small>
        </label>)}
      </div>
    </details>)}
    <MedicationFields title="Reported home medications" items={patient.homeMedications}
      change={(homeMedications) => updatePatient({ homeMedications })} />
    <MedicationFields title="Documented hospital administrations · hours 0–8" hospital
      items={data.hospitalMedications ?? []} change={(hospitalMedications) => change({ ...data, hospitalMedications })} />
    <label className="checkbox-label"><input type="checkbox" checked={data.medicationWindowComplete} onChange={(e) => change({
      ...data, medicationWindowComplete: e.target.checked, hospitalMedications: e.target.checked ? data.hospitalMedications ?? [] : data.hospitalMedications
    })} /> I confirm the hospital administration record is complete for hours 0–8</label>
    {!data.medicationWindowComplete && <p className="muted">The hospital record is incomplete or unknown. Home medication history does not establish hospital administration.</p>}
  </>;
}

function MedicationFields({ title, items, change, hospital = false }: {
  title: string; items: Medication[]; change: (items: Medication[]) => void; hospital?: boolean;
}) {
  function update(index: number, partial: Partial<Medication>) {
    change(items.map((item, position) => position === index ? { ...item, ...partial } : item));
  }

  return <details className="intake-group">
    <summary>{title} <span>{items.length} entries</span></summary>
    {items.map((med, index) => <div className="med-editor" key={index}>
      <label>Medication name<input required maxLength={120} value={med.name} onChange={(e) => update(index, { name: e.target.value })} /></label>
      <label>Documented dose<input maxLength={120} value={med.dose ?? ""} onChange={(e) => update(index, { dose: e.target.value || null })} /></label>
      <label>Documented schedule<input maxLength={120} value={med.schedule ?? ""} onChange={(e) => update(index, { schedule: e.target.value || null })} /></label>
      {hospital && <>
        <label>Hour after admission<input type="number" min="0" max="8" step="any" required value={med.hour ?? ""}
          onChange={(e) => update(index, { hour: e.target.value === "" ? null : e.target.valueAsNumber })} /></label>
        <label>Confirmed model class<select value={med.drugClass ?? ""}
          onChange={(e) => update(index, { drugClass: e.target.value || null })}>
          <option value="">Unknown</option><option value="insulin">Insulin</option><option value="sulfonylurea">Sulfonylurea</option><option value="other">Other</option>
        </select></label>
      </>}
      <button type="button" className="secondary" aria-label={`Remove ${med.name || "medication"}`} onClick={() => change(items.filter((_, pos) => pos !== index))}>Remove</button>
    </div>)}
    <button type="button" className="secondary add-med" disabled={items.length >= 40} onClick={() => change([
      ...items, { name: "", dose: null, schedule: null, status: hospital ? "administered" : "reported", hour: null, drugClass: null }
    ])}>{hospital ? "Add administration" : "Add home medication"}</button>
  </details>;
}

function MedicationReview({ disabled }: { disabled: boolean }) {
  const { report, result, decisions, data } = useDemo();
  if (!report) return null;
  const states = report.items.map((item) => decisions[item.medication.toLowerCase()]?.status ?? "pending");
  return <section className="card medication-review" id="physician-review">
    <div className="panel-heading"><h2 className="icon-heading"><Pill size={20} /> Physician medication review</h2>
      <span className="pill">{result?.mode === "demo" ? "Offline demo · scripted draft" : "Cohere draft · clinician review"}</span></div>
    <p>{report.summary}</p>
    <p className="muted">{report.interpretation}</p>
    {report.considerations.map((line) => <p key={line}>{line}</p>)}
    {report.missing.map((line) => <p className="warning" key={line}>{line}</p>)}
    {report.monitoring.map((line) => <p key={line}>{line}</p>)}
    <p><strong>Review decisions stay in this demo. No orders are issued.</strong></p>
    {disabled && <p className="warning">Intake has changed. Rerun analysis before reviewing this draft.</p>}
    <p className="review-count" role="status">{(["pending", "accepted", "edited", "rejected"] as const).map((status) =>
      `${states.filter((state) => state === status).length} ${status}`).join(" · ")}</p>
    {!report.items.length && <p>No documented medications are available to review.</p>}
    <div className="review-grid"><div><h3>Documented medication</h3></div><div><h3>Proposed review</h3></div></div>
    {report.items.map((item) => <ReviewRow item={item} key={item.medication} disabled={disabled}
      medications={[...data.patient.homeMedications, ...(data.hospitalMedications ?? [])].filter((m) => m.name.toLowerCase() === item.medication.toLowerCase())} />)}
  </section>;
}

function ReviewRow({ item, medications, disabled }: { item: ReviewItem; medications: Medication[]; disabled: boolean }) {
  const { decisions, saveDecision } = useDemo();
  const key = item.medication.toLowerCase();
  const decision = decisions[key];
  const [editing, setEditing] = useState(false);
  const [note, setNote] = useState(decision?.note ?? "");
  return <div className="review-grid review-row">
    <div><strong>{item.medication}</strong><p className="muted">{item.status}</p>
      {medications.map((med, index) => <p className="muted" key={index}>
        {med.status === "reported" ? "Home" : `Hospital · hour ${med.hour}`}: {med.dose ?? "Dose unknown"}{med.schedule && ` · ${med.schedule}`}
      </p>)}
    </div>
    <div className="stack">
      <div className="panel-heading"><strong className="review-action">{item.action}</strong><span className="pill">{decision?.status ?? "pending"}</span></div>
      <p>{item.rationale}</p>
      <p className="muted">{item.uncertainty}</p>
      {!!item.sources.length && <p className="muted">Evidence: {item.sources.map((id) => <a href={`#${id}`} key={id}>{id}</a>)}</p>}
      {decision?.note && <p className="soft preserve">{decision.note}</p>}
      <div className="review-buttons">
        <button className="secondary" disabled={disabled} onClick={() => { saveDecision(key, { status: "accepted" }); setEditing(false); }}>Accept</button>
        <button className="secondary" disabled={disabled} onClick={() => setEditing(!editing)}>Edit</button>
        <button className="secondary" disabled={disabled} onClick={() => { saveDecision(key, { status: "rejected" }); setEditing(false); }}>Reject</button>
      </div>
      {editing && <form className="stack" onSubmit={(event) => {
        event.preventDefault();
        if (!disabled && note.trim()) {
          saveDecision(key, { status: "edited", note: note.trim() });
          setEditing(false);
        }
      }}>
        <label>Simulated review note<textarea rows={2} maxLength={1000} required value={note} onChange={(e) => setNote(e.target.value)} /></label>
        <div><button className="primary" disabled={disabled || !note.trim()}>Save edit</button></div>
      </form>}
    </div>
  </div>;
}
