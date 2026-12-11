"use client";

import { useState, type FormEvent } from "react";
import { Plus } from "lucide-react";
import { Medications, Observations, PatientOverview, RiskSummary } from "./clinical";
import { useDemo } from "./demo-state";

export { Doctor } from "./doctor-plan";
export { PatientView } from "./patient";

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
