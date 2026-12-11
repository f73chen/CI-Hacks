"use client";

import { useState } from "react";

import { Observations } from "./clinical";
import { useDemo } from "./demo-state";
import type { DoctorIntake, Medication, ReviewItem } from "../lib/contracts";

const stages = {
  intake: "Validate intake", model: "Predict risk", retrieval: "Retrieve guidelines",
  reasoning: "Draft proposal", review: "Physician review"
};

export function Doctor() {
  const { data, setData, newIntake, pending, analyze, error, mode, setMode, progress, stale, report, evidence, result } = useDemo();
  const renal = data.patient.labs.find((item) => item.name === "Creatinine");
  return <div className="doctor-workspace">
    <header className="doctor-header"><div>
      <h1>{data.patient.name || "New patient"} <span>· {data.patient.age ?? "Age unknown"}{data.patient.age !== null && " years"}</span></h1>
      <p>{data.patient.diagnosis || "Diagnosis unknown"} · {data.patient.history.filter(Boolean).join(" · ")}</p></div>
      <strong>{result?.mode === "live" ? "Live Stage 1" : result ? "Offline demo" : mode === "live" ? "Live selected" : "Offline demo"}</strong>
    </header>
    <div className="doctor-measures">
      <span>Admission glucose <strong>{data.glucose === null ? "Unknown" : `${data.glucose} mmol/L`}</strong></span>
      <span>Creatinine <strong>{renal?.value ? `${renal.value} ${renal.unit}` : "Unknown"}</strong></span>
      <span>Admission · {renal?.source ?? "source unavailable"}</span>
    </div>
    <form className="doctor-controls" onSubmit={(event) => { event.preventDefault(); void analyze(); }}>
      <fieldset disabled={pending}>
        <label>Analysis mode <select value={mode} onChange={(e) => setMode(e.target.value === "live" ? "live" : "demo")}>
          <option value="demo">Offline demo</option><option value="live">Live Stage 1 + Cohere</option>
        </select></label>
        <button className="primary">{pending ? "Analyzing…" : stale ? "Rerun analysis" : "Analyze & review medications"}</button>
        <details className="doctor-intake"><summary>Patient intake · review / edit</summary>
          <div className="stack form"><button type="button" className="secondary" onClick={newIntake}>Start a new fictional intake</button><IntakeFields data={data} change={setData} /></div>
        </details>
      </fieldset>
      {pending && progress && <p role="status">{stages[progress]}…</p>}
      {error && <p className="warning" role="alert">{error}</p>}
    </form>
    <section className="doctor-risk" aria-label="Hypoglycemia assessment">
      <div><strong>Hypoglycemia · 72 hours</strong>
        <div className="doctor-probability">{result ? `${(result.probability * 100).toLocaleString("en", { maximumFractionDigits: 4 })}%` : "Unavailable"}</div>
        <p>Serum glucose below 4.0 mmol/L</p></div>
      <div className="doctor-risk-details">
        {result ? <><strong>{result.source}</strong>
          {result.missingInputs.length > 0 && <p><strong>Missing / imputed:</strong> {result.missingInputs.join(", ")}</p>}
          {result.assumptions?.length ? <details><summary>Model details</summary>{result.assumptions.map((line) => <p key={line}>{line}</p>)}</details> : null}
        </> : <p>Run analysis to assess risk.</p>}
        {stale && <p className="warning" role="status">Stale assessment · intake changed. Rerun analysis.</p>}
      </div>
    </section>
    {!data.medicationWindowComplete && <p className="warning">Hospital medication administration for hours 0–8 is unconfirmed.</p>}
    {result && data.patient.history.some((item) => /diabetes/i.test(item)) && <section className="doctor-secondary"><h2>Guideline rule</h2>
      <p>Individualize bedside glucose monitoring for people with diabetes. Review the schedule in light of nutrition and care setting.</p>
      <a href="https://www.diabetes.ca/for-professionals/full-guidelines/chapter-16" target="_blank" rel="noreferrer">Diabetes Canada · in-hospital management, recommendation 2 ↗</a>
      <p>Clinician review required.</p>
    </section>}
    {report && <MedicationReview key={JSON.stringify(report)} disabled={stale || pending} />}
    <details className="doctor-secondary"><summary>Retrieved guideline context · {evidence.length} sources</summary>
      {evidence.map((p) => <details key={p.id} className="evidence-row">
        <summary id={p.id}>Ch. {p.chapter} · {p.section} <span>{p.id}</span></summary>
        <p>{p.excerpt}</p><p>Review applicability to this patient.</p><a href={p.url} target="_blank" rel="noreferrer">{p.title} ({p.update}) ↗</a>
      </details>)}
    </details>
    <details className="doctor-secondary"><summary>Glucose observations</summary><Observations /></details>
  </div>;
}

function IntakeFields({ data, change }: { data: DoctorIntake; change: (value: DoctorIntake) => void }) {
  const { patient } = data;
  const updatePatient = (partial: Partial<DoctorIntake["patient"]>) => change({ ...data, patient: { ...patient, ...partial } });
  return <>
    <label>Patient name<input maxLength={180} value={patient.name} onChange={(e) => updatePatient({ name: e.target.value })} /></label>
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
    <div className="panel-heading"><h2>Guideline-informed medication review</h2>
      <span className="pill">{result?.mode === "demo" ? "Offline demo · scripted draft" : "Cohere + retrieved guidance · clinician review"}</span></div>
    <details className="report-detail"><summary>Clinical context and monitoring</summary><p>{report.summary}</p><p>{report.interpretation}</p>{report.considerations.map((line) => <p key={line}>{line}</p>)}
    {report.monitoring.map((line) => <p key={line}>{line}</p>)}</details>
    {report.missing.filter((line) => !line.startsWith("Complete hospital medication")).map((line) => <p className="warning" key={line}>{line}</p>)}
    <p>Clinician review required · no orders issued</p>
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
      <p>{item.rationale}</p><details><summary>Uncertainty</summary><p>{item.uncertainty}</p></details>
      {!!item.sources.length && <EvidenceLinks ids={item.sources} />}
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

function EvidenceLinks({ ids }: { ids: string[] }) {
  const { evidence } = useDemo();
  return <details><summary>Evidence · {ids.join(", ")}</summary>
    {evidence.filter((item) => ids.includes(item.id)).map((item) => <div key={item.id}>
      <p>{item.excerpt}</p><a href={item.url} target="_blank" rel="noreferrer">{item.title} · {item.section} ↗</a>
    </div>)}
  </details>;
}
