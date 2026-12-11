"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useDemo } from "./demo-state";
import type { SymptomId, SymptomReport } from "../lib/contracts";
import { symptomById, symptoms } from "../lib/symptoms";
import { sampleWard } from "../lib/nurse-fixture";
import {
  ALERT_REASONS, GIVEN_KINDS, MAX_CHECK_HOURS, MIN_CHECK_HOURS, describeHours, isAmend, isReport, parseFrequency,
  type AlertReason, type AmendDetail, type GivenKind, type PlanEvent, type PlanEventType, type PlansResponse, type SignedPlan
} from "../lib/nurse-contracts";
import { flagsFor, type Flag } from "../lib/nurse-rules";
import s from "./nurse.module.css";

// Nurse worklist (issue #8). One store: the plan server's signed plans and events, read through
// /api/ward about once a second. The rows are built from those and nothing else is editable here.

const POLL_MS = 1000;
const LOW_MMOL = 4.0;                       // the label's threshold
const RECHECK_AFTER_LOW_MIN = 15;           // chapter 14: recheck 15 minutes after treating a low
const MEAL_TIMES = ["07:30", "11:30", "17:00", "21:30"]; // placeholder routine checks: before meals and at bedtime
const NURSE_TYPES: PlanEventType[] = ["reading", "given", "doctor_alert", "frequency"]; // the entries a nurse may correct
const COLUMNS = 9;
const RESET_PATCH = { events: [], night: false, clock: "19:40" };

// ---- clock helpers (HH:MM on the demo clock) ------------------------------------------------------
const isTime = (value: string) => /^([01]\d|2[0-3]):[0-5]\d$/.test(value);
const toMinutes = (time: string) => { const [h, m] = time.split(":").map(Number); return h * 60 + m; };
const fromMinutes = (total: number) => {
  const wrapped = ((total % 1440) + 1440) % 1440;
  return `${String(Math.floor(wrapped / 60)).padStart(2, "0")}:${String(wrapped % 60).padStart(2, "0")}`;
};
const minutesBetween = (from: string, to: string) => {
  const gap = (toMinutes(to) - toMinutes(from) + 1440) % 1440;
  return gap > 720 ? 0 : gap; // a time that looks later than now counts as now
};
const ago = (from: string, now: string) => {
  const gap = minutesBetween(from, now);
  if (gap === 0) return "just now";
  return gap < 60 ? `${gap} min ago` : `${Math.floor(gap / 60)} h ${gap % 60} min ago`;
};
const wallClock = (iso: string) => new Date(iso).toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false });

function nextAfter(times: string[], now: string) {
  const sorted = [...new Set(times)].sort((a, b) => toMinutes(a) - toMinutes(b));
  return sorted.find((time) => toMinutes(time) > toMinutes(now)) ?? sorted[0];
}

// ---- the store, read through /api/ward -----------------------------------------------------------
type Ward = { data: PlansResponse | null; error: string; checked: boolean };

async function readJson(input: RequestInfo, init?: RequestInit): Promise<{ ok: boolean; body: Record<string, unknown> }> {
  const response = await fetch(input, init);
  const body = (await response.json().catch(() => ({ error: "No reply from the plan server." }))) as Record<string, unknown>;
  return { ok: response.ok && !("error" in body), body };
}

function useWard() {
  const [ward, setWard] = useState<Ward>({ data: null, error: "", checked: false });
  const version = useRef<number | null>(null);
  const alive = useRef(true);

  const refresh = useCallback(async () => {
    try {
      const { ok, body } = await readJson("/api/ward", { cache: "no-store" });
      if (!alive.current) return;
      if (!ok) {
        setWard((previous) => ({ ...previous, error: String(body.error ?? "The plan server is unavailable."), checked: true }));
        return;
      }
      const data = body as unknown as PlansResponse;
      if (data.version !== version.current) {
        version.current = data.version;
        setWard({ data, error: "", checked: true });
      } else {
        setWard((previous) => previous.error ? { ...previous, error: "", checked: true } : previous);
      }
    } catch {
      if (alive.current) setWard((previous) => ({ ...previous, error: "The app could not reach /api/ward.", checked: true }));
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    let timer: ReturnType<typeof setTimeout>;
    const loop = async () => { await refresh(); if (alive.current) timer = setTimeout(loop, POLL_MS); };
    void loop();
    return () => { alive.current = false; clearTimeout(timer); };
  }, [refresh]);

  const send = useCallback(async (to: "event" | "state", payload: unknown) => {
    const { ok, body } = await readJson(`/api/ward?to=${to}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
    });
    if (!ok) throw new Error(String(body.error ?? "The plan server refused the event."));
    await refresh();
  }, [refresh]);

  return { ...ward, send };
}

// ---- rows: everything the table shows, derived from the plan and its events ----------------------
type Applied = PlanEvent & { corrected?: boolean; voided?: boolean };
type ReportView = { report: SymptomReport; at: string; source: "server" | "browser"; acknowledged: boolean };
type Row = {
  plan: SignedPlan;
  events: Applied[];               // this patient's events with corrections applied, oldest first
  meds: "Insulin" | "Sulfonylurea" | "Insulin and sulfonylurea" | "Neither";
  kidney: string;
  eating: { label: string; source: string };
  lastGlucose: { value: number; at: string | null; low: boolean; source: string } | null;
  frequency: { hours: number; at: string } | null;   // checks every N hours, set by the nurse
  nextCheck: { at: string; why: string };
  reports: ReportView[];           // every report, newest first; the row shows the unacknowledged ones
  alert: { at: string; reason: string } | null;
  flags: Flag[];                   // red labels from lib/nurse-rules.ts
};

function applyAmendments(events: PlanEvent[]): Applied[] {
  const fixes = new Map<string, AmendDetail>();
  for (const event of events) {
    if (event.type === "amend" && isAmend(event.detail)) fixes.set(event.detail.id, { ...(fixes.get(event.detail.id) ?? { id: event.detail.id }), ...event.detail });
  }
  return events.filter((event) => event.type !== "amend").map((event) => {
    const fix = event.id ? fixes.get(event.id) : undefined;
    if (!fix) return event;
    if (fix.void) return { ...event, voided: true };
    return { ...event, at: fix.at ?? event.at, detail: fix.detail !== undefined ? fix.detail : event.detail, corrected: true };
  });
}

const text = (detail: PlanEvent["detail"]) => (typeof detail === "string" ? detail : "");
const reading = (event: Applied) => (event.type === "reading" ? Number.parseFloat(text(event.detail)) : Number.NaN);

function buildRow(plan: SignedPlan, allEvents: PlanEvent[], browserReports: SymptomReport[], clock: string): Row {
  const events = applyAmendments(allEvents.filter((event) => event.patient === plan.patient.id));
  const active = events.filter((event) => !event.voided);
  const classes = plan.medicines.map((medicine) => medicine.cls);
  const insulin = classes.some((cls) => cls.startsWith("insulin"));
  const sulfonylurea = classes.includes("sulfonylurea");
  const facts = plan.facts;

  const readings = active.filter((event) => Number.isFinite(reading(event)));
  const last = readings[readings.length - 1];
  const lastGlucose = last ? { value: reading(last), at: last.at, low: reading(last) < LOW_MMOL, source: "bedside" }
    : facts?.admission_glucose != null ? { value: facts.admission_glucose, at: null, low: facts.admission_glucose < LOW_MMOL, source: "admission" }
      : null;

  const acknowledged = new Set(active.filter((event) => event.type === "report_ack").map((event) => text(event.detail)));
  const lastReadingIndex = active.lastIndexOf(last);
  const reports: ReportView[] = active.flatMap((event, index) => isReport(event.detail)
    ? [{ report: event.detail, at: event.at, source: "server" as const, acknowledged: acknowledged.has(event.detail.id) || index < lastReadingIndex }]
    : []);
  for (const report of browserReports) {
    if (!reports.some((item) => item.report.id === report.id)) {
      reports.push({ report, at: wallClock(report.time), source: "browser", acknowledged: acknowledged.has(report.id) });
    }
  }
  reports.reverse();

  const lastGiven = [...active].reverse().find((event) => event.type === "given");
  const lastMeal = [...active].reverse().find((event) => event.type === "given" && /^(meal_|npo)/.test(text(event.detail)));
  const reportedMeal = reports.find((item) => item.report.ateLastMeal !== null)?.report.ateLastMeal ?? null;
  const eating = lastMeal
    ? { label: GIVEN_KINDS[text(lastMeal.detail) as GivenKind], source: `nurse, ${lastMeal.at}` }
    : reportedMeal ? { label: `Ate ${reportedMeal} of last meal`, source: "patient report" }
      : facts?.eating_less === true ? { label: "Eating less", source: "admission note" }
        : facts?.eating_less === false ? { label: "Eating as usual", source: "admission note" }
          : { label: "Not recorded", source: "" };
  void lastGiven;

  const lastFrequency = [...active].reverse().find((event) => event.type === "frequency");
  const hours = lastFrequency ? parseFrequency(text(lastFrequency.detail)) : null;
  const frequency = lastFrequency && hours !== null ? { hours, at: lastFrequency.at } : null;

  let nextCheck: Row["nextCheck"];
  if (last && reading(last) < LOW_MMOL) {
    nextCheck = { at: fromMinutes(toMinutes(last.at) + RECHECK_AFTER_LOW_MIN), why: "recheck after low" };
  } else if (frequency && lastFrequency) {
    // Count from the later of the last reading and the moment the nurse set the interval.
    const anchor = last && active.indexOf(last) > active.indexOf(lastFrequency) ? last.at : frequency.at;
    const interval = Math.max(1, Math.round(frequency.hours * 60));
    const due = fromMinutes(toMinutes(anchor) + (Math.floor(minutesBetween(anchor, clock) / interval) + 1) * interval);
    const at = nextAfter([due, ...plan.testing.extra_checks], clock);
    nextCheck = { at, why: at === due ? `every ${describeHours(frequency.hours)}, set by nurse` : "extra check, signed" };
  } else {
    const at = nextAfter([...MEAL_TIMES, ...plan.testing.extra_checks], clock);
    nextCheck = { at, why: plan.testing.extra_checks.includes(at) ? "extra check, signed" : "routine" };
  }

  const lastAlert = [...active].reverse().find((event) => event.type === "doctor_alert");
  const alert = lastAlert ? { at: lastAlert.at, reason: ALERT_REASONS[text(lastAlert.detail) as AlertReason] ?? text(lastAlert.detail) } : null;

  const waiting = reports.filter((item) => !item.acknowledged);
  const before = readings.length > 1 ? readings[readings.length - 2] : undefined;
  const previousLow = before && reading(before) < LOW_MMOL ? { value: reading(before), at: before.at } : null;
  const eatingCode = lastMeal ? ({ meal_all: "all", meal_some: "some", meal_none: "none", npo: "npo" } as const)[text(lastMeal.detail) as "meal_all" | "meal_some" | "meal_none" | "npo"] ?? null
    : reportedMeal ?? (facts?.eating_less ? "less" as const : null);
  const flags = flagsFor({
    lastGlucose: lastGlucose?.value ?? null,
    lastGlucoseAt: lastGlucose?.at ?? null,
    previousLow,
    minutesBetweenLows: previousLow && last ? minutesBetween(previousLow.at, last.at) : null,
    waitingSymptoms: waiting.flatMap((item) => [...new Set<SymptomId>([...item.report.tapped, ...item.report.matched.map((m) => m.symptom)])]),
    onInsulinOrSulfonylurea: insulin || sulfonylurea,
    eating: eatingCode
  });
  return {
    plan, events,
    meds: insulin && sulfonylurea ? "Insulin and sulfonylurea" : insulin ? "Insulin" : sulfonylurea ? "Sulfonylurea" : "Neither",
    kidney: facts?.egfr != null ? `eGFR ${facts.egfr}` : "Not documented",
    eating, lastGlucose, frequency, nextCheck, reports, alert, flags
  };
}

const pending = (row: Row) => row.reports.filter((item) => !item.acknowledged);
const score = (row: Row) => row.plan.risk?.probability ?? (row.plan.tier === "high" ? 0.5 : 0);

function sortRows(rows: Row[]) {
  const rank = (row: Row) => (row.flags.some((flag) => flag.level === "red") ? 4 : 0) + (row.flags.length ? 2 : 0) + (pending(row).length ? 1 : 0);
  return [...rows].sort((a, b) => rank(b) - rank(a) || score(b) - score(a));
}

const reportTerms = (report: SymptomReport) => {
  const ids = [...new Set<SymptomId>([...report.tapped, ...report.matched.map((item) => item.symptom)])];
  return ids.map((id) => symptomById[id].term);
};
const reporterWord = (report: SymptomReport) => report.reporter === "family" ? "family" : report.reporter === "patient" ? "patient" : "reporter not given";
const percent = (value: number) => `${(value * 100).toFixed(1)}%`;
const TINT_FULL_AT = 0.15; // a score this high gets the full tint; the ward average is 0.025
const riskTint = (value: number) => ({ background: `color-mix(in srgb, var(--warn) ${Math.round(Math.min(1, value / TINT_FULL_AT) * 45)}%, #fff)` });

// ---- the page -----------------------------------------------------------------------------------
export function Nurse() {
  const { data, error, checked, send } = useWard();
  const { reports: browserReports } = useDemo();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const clock = data?.clock ?? "19:40";

  const rows = useMemo(() => {
    const plans = [...(data?.plans ?? []), ...sampleWard];
    const real = plans.find((plan) => !plan.sample);
    const events = data?.events ?? [];
    // Reports the patient page saved in this browser belong to the loaded case, the server's real plan.
    return sortRows(plans.map((plan) => buildRow(plan, events, real && plan === real ? browserReports : [], clock)));
  }, [data, browserReports, clock]);
  const realPlans = data?.plans.length ?? 0;

  return <div className={s.page}>
    <section aria-labelledby="ward-heading">
      <div className={s.wardHead}>
        <h2 id="ward-heading" className={s.sectionHeading}>Ward worklist</h2>
        <p className={s.status} role="status">
          {!checked ? "Connecting to the plan server…"
            : error ? <span className={s.warn}>{error}</span>
              : realPlans ? `${clock} · ${realPlans} signed ${realPlans === 1 ? "plan" : "plans"}`
                : `${clock} · no signed plan yet. Mrs. Gupta joins the list once the doctor signs.`}
        </p>
      </div>

      <div className={s.scroll} role="region" aria-label="Patient worklist, scrolls sideways on narrow screens" tabIndex={0}>
        <table className={s.table}>
          <thead>
            <tr>
              <th scope="col">Patient</th>
              <th scope="col">Risk of a low, 72 h</th>
              <th scope="col">Insulin / SU</th>
              <th scope="col">Kidney</th>
              <th scope="col">Eating</th>
              <th scope="col">Last glucose</th>
              <th scope="col">Next check</th>
              <th scope="col">Symptoms reported</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const open = selectedId === row.plan.patient.id;
              return <Fragment key={row.plan.patient.id}>
                <WorklistRow row={row} clock={clock} open={open} onOpen={() => setSelectedId(open ? null : row.plan.patient.id)} send={send} />
                {open && <tr className={s.panelRow}><td colSpan={COLUMNS}>
                  <PatientPanel row={row} clock={clock} send={send} />
                </td></tr>}
              </Fragment>;
            })}
          </tbody>
        </table>
      </div>
    </section>

    <DemoTool rows={rows} clock={clock} send={send} />
  </div>;
}

type Send = (to: "event" | "state", payload: unknown) => Promise<void>;

function WorklistRow({ row, clock, open, onOpen, send }: { row: Row; clock: string; open: boolean; onOpen: () => void; send: Send }) {
  const { plan } = row;
  const waiting = pending(row);
  const risk = plan.risk?.probability;
  return <tr className={waiting.length ? s.needsAttention : undefined} data-open={open || undefined}>
    <td>
      <button type="button" className={s.rowOpen} onClick={onOpen} aria-expanded={open}>
        Bed {plan.patient.bed ?? "—"} · {plan.patient.name}{plan.patient.age !== null && `, ${plan.patient.age}`}
      </button>
      {row.flags.length > 0 && <span className={s.flags}>{row.flags.map((flag) =>
        <span className={flag.level === "red" ? s.flag : s.flagWarn} key={flag.label} title={`${flag.why} (${flag.source})`}>{flag.label}</span>)}</span>}
      {(plan.changes_pending || row.alert) && <span className={s.meta}>
        {plan.changes_pending && <span className={s.warn}>Changes pending, unsigned</span>}
        {row.alert && <span>Doctor alerted {row.alert.at} · {row.alert.reason}</span>}
      </span>}
    </td>
    <td className={`${s.num} ${s.risk}`} style={risk != null ? riskTint(risk) : undefined}>
      {risk != null ? <><strong>{percent(risk)}</strong> {plan.tier === "high" ? "High" : "Routine"}</> : plan.tier === "high" ? "High" : "Routine"}
    </td>
    <td>{row.meds}</td>
    <td className={s.num}>{row.kidney}</td>
    <td>{row.eating.label}</td>
    <td className={s.num}>
      {row.lastGlucose ? <>
        <strong>{row.lastGlucose.value.toFixed(1)}</strong> mmol/L
        {row.lastGlucose.at && <span className={s.meta}>{ago(row.lastGlucose.at, clock)}</span>}
      </> : "None recorded"}
    </td>
    <td className={s.num}>{row.nextCheck.at}</td>
    <td>{waiting.length ? <ReportsCell reports={waiting} patient={plan.patient.id} send={send} /> : <span className={s.quiet}>None waiting</span>}</td>
    <td><button type="button" className="secondary" onClick={onOpen} aria-expanded={open}>{open ? "Close" : "Open"}</button></td>
  </tr>;
}

// Every report waiting for this patient, and one Acknowledge for all of them.
function ReportsCell({ reports, patient, send }: { reports: ReportView[]; patient: string; send: Send }) {
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  async function acknowledge() {
    setBusy(true); setFailure("");
    try { for (const item of reports) await send("event", { patient, type: "report_ack", detail: item.report.id }); }
    catch (problem) { setFailure(problem instanceof Error ? problem.message : "Could not acknowledge."); }
    finally { setBusy(false); }
  }
  // One line for the patient: every symptom named across the waiting reports, once each, in chapter 14
  // order, with the latest report's time. The quotes and the meal answer follow.
  const ids = new Set<SymptomId>(reports.flatMap(({ report }) => [...report.tapped, ...report.matched.map((item) => item.symptom)]));
  const terms = symptoms.filter((item) => ids.has(item.id)).map((item) => item.term);
  const latest = reports[0];
  const quotes = reports.flatMap(({ report }) => report.text ? [report.text.english ?? report.text.original] : []);
  const others = reports.flatMap(({ report }) => report.other.map((other) => other.quote));
  const meal = reports.find(({ report }) => report.ateLastMeal !== null)?.report.ateLastMeal ?? null;
  return <div className={s.reports}>
    <div className={s.report}>
      <span>
        <strong>{terms.length ? terms.join(", ") : quotes.length ? "Message only" : meal ? "Meal answer only" : "No symptoms"}</strong>
        {` · ${latest.at}`}
        {reports.some(({ report }) => report.ai === "pending") && " · matching words…"}
        {reports.some(({ report }) => report.ai === "failed") && " · taps and words only"}
      </span>
      {[...new Set(quotes)].map((quote) => <span className={s.quote} key={quote}>“{quote}”</span>)}
      {others.length > 0 && <span className={s.meta}>Also: {[...new Set(others)].map((quote) => `“${quote}”`).join(", ")}</span>}
      {meal && <span className={s.meta}>Ate {meal} of last meal</span>}
    </div>
    <button type="button" className={s.small} onClick={acknowledge} disabled={busy}>{busy ? "Saving…" : "Acknowledge"}</button>
    {failure && <span className={s.warnText} role="alert">{failure}</span>}
  </div>;
}

// ---- the open patient: medicines, actions, log --------------------------------------------------
function useAction(send: Send) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  async function run(payload: unknown, done: string, to: "event" | "state" = "event") {
    setBusy(true); setNote(null);
    try { await send(to, payload); setNote({ ok: true, text: done }); return true; }
    catch (problem) { setNote({ ok: false, text: problem instanceof Error ? problem.message : "The plan server refused it." }); return false; }
    finally { setBusy(false); }
  }
  return { busy, note, run };
}

function Feedback({ note }: { note: { ok: boolean; text: string } | null }) {
  if (!note) return null;
  return <p className={note.ok ? s.ok : s.warnText} role={note.ok ? "status" : "alert"}>{note.text}</p>;
}

function PatientPanel({ row, clock, send }: { row: Row; clock: string; send: Send }) {
  const { plan } = row;
  const id = plan.patient.id;
  return <section className={s.panel} aria-labelledby="patient-heading">
    <div className={s.panelHead}>
      <div>
        <h2 id="patient-heading" className={s.sectionHeading}>Bed {plan.patient.bed ?? "—"} · {plan.patient.name}{plan.sample && " · sample"}</h2>
        <p className={s.context}>Signed plan {plan.signed.at}{plan.changes_pending && " · the doctor is editing; shown values may be the unsigned draft"} · low-sugar protocol {plan.testing.protocol_on ? "on" : "off"} · extra checks {plan.testing.extra_checks.length ? plan.testing.extra_checks.join(", ") : "none"}</p>
      </div>
    </div>

    <div className={s.panelGrid}>
      <div className={s.column}>
        <h3 className={s.subHeading}>Diabetes medicines in the signed plan</h3>
        <table className={s.subTable}>
          <thead><tr><th scope="col">Medicine</th><th scope="col">Home dose</th><th scope="col">Signed action</th></tr></thead>
          <tbody>{plan.medicines.map((medicine) => <tr key={medicine.key}>
            <td>{medicine.drug}</td>
            <td>{medicine.home_dose ?? "—"}</td>
            <td>{medicine.action === "reduce" ? `Reduce to ${medicine.new_dose ?? "dose not entered"}` : medicine.action === "hold" ? "Hold" : medicine.action === "continue" ? "Continue" : medicine.action === "increase" ? "Increase" : "No choice signed"}</td>
          </tr>)}</tbody>
        </table>
        {plan.medicines.length === 0 && <p className={s.quiet}>No diabetes medicines in the plan.</p>}

        <h3 className={s.subHeading}>Reports from the bedside</h3>
        {row.reports.length === 0 ? <p className={s.quiet}>None.</p> : <ul className={s.plainList}>{row.reports.map((item) =>
          <li key={item.report.id}>
            <span>{reportTerms(item.report).join(", ") || "No symptoms named"} · {reporterWord(item.report)} · {item.at}</span>
            <span className={s.meta}>{item.acknowledged ? "Acknowledged" : "Waiting"}{item.source === "browser" && " · from this browser, not yet on the server"}</span>
          </li>)}</ul>}
      </div>

      <div className={s.column}>
        <ReadingForm patient={id} send={send} />
        <GivenForm patient={id} send={send} />
        <AlertForm patient={id} send={send} />
        <FrequencyForm patient={id} current={row.frequency} send={send} />
      </div>
    </div>

    <EventLog row={row} clock={clock} send={send} />
  </section>;
}

function ReadingForm({ patient, send }: { patient: string; send: Send }) {
  const { busy, note, run } = useAction(send);
  const [value, setValue] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    const number = Number.parseFloat(value);
    if (!Number.isFinite(number) || number <= 0 || number > 50) { return; }
    if (await run({ patient, type: "reading", detail: number.toFixed(1) }, `Reading ${number.toFixed(1)} mmol/L saved.`)) setValue("");
  }
  return <form className={s.action} onSubmit={submit}>
    <h3 className={s.subHeading}>Record a glucose reading</h3>
    <div className={s.controls}>
      <label className={s.field}>Glucose, mmol/L
        <input type="number" inputMode="decimal" min="0.1" max="50" step="0.1" required value={value} onChange={(event) => setValue(event.target.value)} />
      </label>
      <button className="primary" disabled={busy}>{busy ? "Saving…" : "Save reading"}</button>
    </div>
    <p className={s.meta}>Below {LOW_MMOL.toFixed(1)} counts as a low. A reading never changes the admission risk.</p>
    <Feedback note={note} />
  </form>;
}

function GivenForm({ patient, send }: { patient: string; send: Send }) {
  const { busy, note, run } = useAction(send);
  const [kind, setKind] = useState<GivenKind>("oral_glucose");
  const [units, setUnits] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    const detail = kind === "insulin_given" ? `insulin_given:${units.trim()}` : kind;
    if (kind === "insulin_given" && !units.trim()) return;
    if (await run({ patient, type: "given", detail }, `Logged: ${GIVEN_KINDS[kind]}${kind === "insulin_given" ? `, ${units.trim()} units` : ""}.`)) setUnits("");
  }
  return <form className={s.action} onSubmit={submit}>
    <h3 className={s.subHeading}>Log what was given</h3>
    <div className={s.controls}>
      <label className={s.field}>What
        <select value={kind} onChange={(event) => setKind(event.target.value as GivenKind)}>
          {(Object.keys(GIVEN_KINDS) as GivenKind[]).map((key) => <option key={key} value={key}>{GIVEN_KINDS[key]}</option>)}
        </select>
      </label>
      {kind === "insulin_given" && <label className={s.field}>Units
        <input type="number" inputMode="decimal" min="0.5" max="200" step="0.5" required value={units} onChange={(event) => setUnits(event.target.value)} />
      </label>}
      <button className="primary" disabled={busy}>{busy ? "Saving…" : "Log"}</button>
    </div>
    <p className={s.meta}>A record of what happened. It is not an order.</p>
    <Feedback note={note} />
  </form>;
}

function AlertForm({ patient, send }: { patient: string; send: Send }) {
  const { busy, note, run } = useAction(send);
  const [reason, setReason] = useState<AlertReason>("glucose_below_4");
  async function submit(event: FormEvent) {
    event.preventDefault();
    await run({ patient, type: "doctor_alert", detail: reason }, `Doctor alerted: ${ALERT_REASONS[reason]}. It shows on the doctor view under “Since you signed”.`);
  }
  return <form className={s.action} onSubmit={submit}>
    <h3 className={s.subHeading}>Alert the doctor</h3>
    <div className={s.controls}>
      <label className={s.field}>Reason
        <select value={reason} onChange={(event) => setReason(event.target.value as AlertReason)}>
          {(Object.keys(ALERT_REASONS) as AlertReason[]).map((key) => <option key={key} value={key}>{ALERT_REASONS[key]}</option>)}
        </select>
      </label>
      <button className="primary" disabled={busy}>{busy ? "Sending…" : "Alert doctor"}</button>
    </div>
    <p className={s.meta}>Adds to the hospital’s own escalation; it does not replace it.</p>
    <Feedback note={note} />
  </form>;
}

function FrequencyForm({ patient, current, send }: { patient: string; current: Row["frequency"]; send: Send }) {
  const { busy, note, run } = useAction(send);
  const [hours, setHours] = useState(String(current?.hours ?? 4));
  const value = Number.parseFloat(hours);
  const valid = Number.isFinite(value) && value >= MIN_CHECK_HOURS && value <= MAX_CHECK_HOURS;
  const clamp = (next: number) => Math.min(MAX_CHECK_HOURS, Math.max(MIN_CHECK_HOURS, Math.round(next * 100) / 100));
  const step = (delta: number) => setHours(String(clamp((valid ? value : 4) + delta)));
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid) return;
    await run({ patient, type: "frequency", detail: `every:${value}` }, `Checks every ${describeHours(value)}.`);
  }
  return <form className={s.action} onSubmit={submit}>
    <h3 className={s.subHeading}>Check frequency</h3>
    <div className={s.controls}>
      <div className={s.field}>
        <label htmlFor={`hours-${patient}`}>Check every (hours)</label>
        <div className={s.stepper}>
          <button type="button" onClick={() => step(-0.5)} aria-label="Less often by half an hour" disabled={busy}>−</button>
          <input id={`hours-${patient}`} type="number" inputMode="decimal" min={MIN_CHECK_HOURS} max={MAX_CHECK_HOURS} step="any" required
            value={hours} onChange={(event) => setHours(event.target.value)} />
          <button type="button" onClick={() => step(0.5)} aria-label="More often by half an hour" disabled={busy}>+</button>
        </div>
      </div>
      <button className="primary" disabled={busy || !valid}>{busy ? "Saving…" : "Set"}</button>
    </div>
    <p className={s.meta}>{valid ? `That is every ${describeHours(value)}. ` : `Enter ${MIN_CHECK_HOURS} to ${MAX_CHECK_HOURS} hours, any decimal; 0.5 is 30 minutes. `}
      {current ? `Now every ${describeHours(current.hours)}, set by nurse at ${current.at}.` : "Now before meals and at bedtime (routine)."} The doctor’s signed extra checks always stay.</p>
    <Feedback note={note} />
  </form>;
}

// ---- the event log, with corrections to the nurse's own entries ---------------------------------
function describe(event: Applied): string {
  const detail = event.detail;
  switch (event.type) {
    case "reading": return `Glucose ${text(detail)} mmol/L`;
    case "given": {
      const [kind, units] = text(detail).split(":");
      return kind in GIVEN_KINDS ? `${GIVEN_KINDS[kind as GivenKind]}${units ? `, ${units} units` : ""}` : `Given: ${text(detail)}`;
    }
    case "doctor_alert": return `Doctor alerted · ${ALERT_REASONS[text(detail) as AlertReason] ?? text(detail)}`;
    case "frequency": {
      const hours = parseFrequency(text(detail));
      return hours === null ? `Check frequency: ${text(detail)}` : `Checks every ${describeHours(hours)}`;
    }
    case "symptom_report": return isReport(detail) ? `Report: ${reportTerms(detail).join(", ") || "no symptoms named"} (${reporterWord(detail)})` : "Report";
    case "report_ack": { const count = text(detail).split(",").filter(Boolean).length; return count > 1 ? `${count} reports acknowledged` : "Report acknowledged"; }
    case "symptom": return `Bedside card: ${text(detail)}`;
    case "call": return "Call from the bedside card";
    case "cancel_call": return "Call cancelled";
    case "ack": return "On my way";
    case "nurse_flag": return "Check added";
    case "remove_flag": return "Added check removed";
    case "seen": return "Row seen";
    default: return event.type;
  }
}

// Acknowledging a patient's waiting reports posts one event per report; the log shows them as one line.
function groupAcks(events: Applied[]): Applied[] {
  const out: Applied[] = [];
  for (const event of events) {
    const previous = out[out.length - 1];
    if (event.type === "report_ack" && previous?.type === "report_ack" && previous.at === event.at && !previous.voided && !event.voided) {
      out[out.length - 1] = { ...previous, detail: `${text(previous.detail)},${text(event.detail)}` };
    } else {
      out.push(event);
    }
  }
  return out;
}

function EventLog({ row, clock, send }: { row: Row; clock: string; send: Send }) {
  const events = groupAcks(row.events).reverse();
  return <div className={s.log}>
    <h3 className={s.subHeading}>Event log</h3>
    {events.length === 0 ? <p className={s.quiet}>Nothing recorded yet.</p> : <table className={s.subTable}>
      <thead><tr><th scope="col">Time</th><th scope="col">Entry</th></tr></thead>
      <tbody>{events.map((event, index) => <LogRow key={event.id ?? `${event.type}-${index}`} event={event} patient={row.plan.patient.id} clock={clock} send={send} />)}</tbody>
    </table>}
  </div>;
}

function LogRow({ event, patient, clock, send }: { event: Applied; patient: string; clock: string; send: Send }) {
  const { busy, note, run } = useAction(send);
  const [editing, setEditing] = useState(false);
  const [at, setAt] = useState(event.at);
  const [detail, setDetail] = useState(text(event.detail));
  const correctable = Boolean(event.id) && NURSE_TYPES.includes(event.type) && !event.voided;

  async function save(formEvent: FormEvent) {
    formEvent.preventDefault();
    if (!isTime(at)) return;
    const fix: AmendDetail = { id: event.id as string, at };
    if (detail !== text(event.detail)) fix.detail = detail;
    if (await run({ patient, type: "amend", detail: fix }, "Corrected. The original stays in the record.")) setEditing(false);
  }
  async function remove() {
    if (await run({ patient, type: "amend", detail: { id: event.id as string, void: true } }, "Removed. The original stays in the record.")) setEditing(false);
  }

  return <>
    <tr className={event.voided ? s.voided : undefined}>
      <td className={s.num}>{event.at}<span className={s.meta}>{ago(event.at, clock)}</span></td>
      <td className={s.entry}>
        <span>{describe(event)}{event.voided ? " · removed" : event.corrected ? " · corrected" : ""}</span>
        {correctable && <button type="button" className={s.small} onClick={() => setEditing(!editing)} aria-expanded={editing}>{editing ? "Cancel" : "Correct"}</button>}
      </td>
    </tr>
    {editing && <tr><td colSpan={2}>
      <form className={s.correction} onSubmit={save}>
        <label className={s.field}>Time (HH:MM)
          <input value={at} onChange={(input) => setAt(input.target.value)} pattern="([01]\d|2[0-3]):[0-5]\d" required />
        </label>
        {event.type === "reading" && <label className={s.field}>Glucose, mmol/L
          <input type="number" inputMode="decimal" min="0.1" max="50" step="0.1" value={detail} onChange={(input) => setDetail(input.target.value)} required />
        </label>}
        <button className="primary" disabled={busy}>{busy ? "Saving…" : "Save correction"}</button>
        <button type="button" className="secondary" disabled={busy} onClick={remove}>Remove entry</button>
        <Feedback note={note} />
      </form>
    </td></tr>}
  </>;
}

// ---- demo tool: the clock and sample events, never a clinical value ------------------------------
type PlaceKind = "reading" | "given" | "symptom_report" | "doctor_alert";

function DemoTool({ rows, clock, send }: { rows: Row[]; clock: string; send: Send }) {
  const clockAction = useAction(send);
  const placeAction = useAction(send);
  const resetAction = useAction(send);
  const [newClock, setNewClock] = useState(clock);
  const [patient, setPatient] = useState(rows[0]?.plan.patient.id ?? "");
  const [kind, setKind] = useState<PlaceKind>("symptom_report");
  const [value, setValue] = useState("4.6");
  const [given, setGiven] = useState<GivenKind>("oral_glucose");
  const [tapped, setTapped] = useState<SymptomId[]>(["trembling"]);
  const toggle = (id: SymptomId) => setTapped((previous) => previous.includes(id) ? previous.filter((item) => item !== id) : [...previous, id]);
  const [reason, setReason] = useState<AlertReason>("symptoms");
  const [at, setAt] = useState("03:02");
  const target = rows.find((row) => row.plan.patient.id === patient) ?? rows[0];

  async function setClock(event: FormEvent) {
    event.preventDefault();
    if (!isTime(newClock)) return;
    await clockAction.run({ patch: { clock: newClock, night: true } }, `Demo clock set to ${newClock}.`, "state");
  }
  async function place(event: FormEvent) {
    event.preventDefault();
    if (!target || !isTime(at) || (kind === "symptom_report" && tapped.length === 0)) return;
    const id = target.plan.patient.id;
    const payload = kind === "reading" ? { patient: id, type: "reading", detail: Number.parseFloat(value).toFixed(1), at }
      : kind === "given" ? { patient: id, type: "given", detail: given, at }
        : kind === "doctor_alert" ? { patient: id, type: "doctor_alert", detail: reason, at }
          : { patient: id, type: "symptom_report", at, detail: {
            id: `sample-${Date.now().toString(36)}`, time: new Date().toISOString(), reporter: "patient",
            tapped: symptoms.map((item) => item.id).filter((id) => tapped.includes(id)),
            text: null, matched: [], other: [], ateLastMeal: null, ai: "done"
          } satisfies SymptomReport };
    await placeAction.run(payload, `Placed at ${at} for ${target.plan.patient.name}.`);
  }
  async function reset() {
    await resetAction.run({ patch: RESET_PATCH }, "Events cleared and the clock reset to 19:40. Signed plans are untouched.", "state");
  }

  return <details className={s.demo}>
    <summary>Demo tool: set the clock, place a sample event, start over</summary>
    <div className={s.demoBody}>
      <form className={s.action} onSubmit={setClock}>
        <h3 className={s.subHeading}>Demo clock</h3>
        <div className={s.controls}>
          <label className={s.field}>Time (HH:MM)<input value={newClock} onChange={(event) => setNewClock(event.target.value)} pattern="([01]\d|2[0-3]):[0-5]\d" required /></label>
          <button className="secondary" disabled={clockAction.busy}>Set clock</button>
        </div>
        <Feedback note={clockAction.note} />
      </form>

      <form className={s.action} onSubmit={place}>
        <h3 className={s.subHeading}>Place an event in time</h3>
        <div className={s.controls}>
          <label className={s.field}>Patient
            <select value={target?.plan.patient.id ?? ""} onChange={(event) => setPatient(event.target.value)}>
              {rows.map((row) => <option key={row.plan.patient.id} value={row.plan.patient.id}>{row.plan.patient.name}{row.plan.sample ? " (sample)" : ""}</option>)}
            </select>
          </label>
          <label className={s.field}>Event
            <select value={kind} onChange={(event) => setKind(event.target.value as PlaceKind)}>
              <option value="symptom_report">Symptom report</option>
              <option value="reading">Glucose reading</option>
              <option value="given">Something given</option>
              <option value="doctor_alert">Doctor alert</option>
            </select>
          </label>
          {kind === "reading" && <label className={s.field}>Glucose, mmol/L<input type="number" min="0.1" max="50" step="0.1" value={value} onChange={(event) => setValue(event.target.value)} required /></label>}
          {kind === "given" && <label className={s.field}>What
            <select value={given} onChange={(event) => setGiven(event.target.value as GivenKind)}>
              {(Object.keys(GIVEN_KINDS) as GivenKind[]).map((key) => <option key={key} value={key}>{GIVEN_KINDS[key]}</option>)}
            </select>
          </label>}
          {kind === "symptom_report" && <fieldset className={s.symptomPick}>
            <legend>Symptoms (one report)</legend>
            {symptoms.map((item) => <label key={item.id}>
              <input type="checkbox" checked={tapped.includes(item.id)} onChange={() => toggle(item.id)} /> {item.term}
            </label>)}
          </fieldset>}
          {kind === "doctor_alert" && <label className={s.field}>Reason
            <select value={reason} onChange={(event) => setReason(event.target.value as AlertReason)}>
              {(Object.keys(ALERT_REASONS) as AlertReason[]).map((key) => <option key={key} value={key}>{ALERT_REASONS[key]}</option>)}
            </select>
          </label>}
          <label className={s.field}>At (HH:MM)<input value={at} onChange={(event) => setAt(event.target.value)} pattern="([01]\d|2[0-3]):[0-5]\d" required /></label>
          <button className="secondary" disabled={placeAction.busy || !target}>Place event</button>
        </div>
        <Feedback note={placeAction.note} />
      </form>

      <div className={s.action}>
        <h3 className={s.subHeading}>Start over</h3>
        <div className={s.controls}><button type="button" className="secondary" disabled={resetAction.busy} onClick={reset}>Clear events and reset the clock</button></div>
        <Feedback note={resetAction.note} />
      </div>
    </div>
  </details>;
}
