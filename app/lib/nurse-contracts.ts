// What the nurse view reads from GET /api/plans and writes with POST /api/event (docs/nurse-handoff.md).
// Field names follow the plan store, so they stay snake_case.
import type { SymptomReport } from "./contracts";

export type PlanEventType =
  | "symptom" | "call" | "cancel_call" | "ack" | "reading" | "nurse_flag" | "remove_flag" | "seen"
  | "given" | "doctor_alert" | "frequency" | "symptom_report" | "report_ack" | "amend";

export type AmendDetail = { id: string; at?: string; detail?: string | SymptomReport | null; void?: boolean };

export type PlanEvent = {
  id?: string;
  patient: string;
  type: PlanEventType;
  detail: string | SymptomReport | AmendDetail | null;
  at: string; // HH:MM on the demo clock
};

export type PlanMedicine = {
  key: string;
  drug: string;
  cls: string;
  home_dose: string | null;
  action: "hold" | "reduce" | "continue" | "increase" | null;
  new_dose: string | null;
};

export type SignedPlan = {
  patient: { id: string; name: string; bed: string | null; age: number | null };
  tier: "high" | "routine";
  risk?: { probability: number | null; tier: "high" | "routine" };
  facts?: { egfr: number | null; eating_less: boolean | null; admission_glucose: number | null };
  signed: { at: string };
  changes_pending: boolean;
  medicines: PlanMedicine[];
  testing: { extra_checks: string[]; protocol_on: boolean };
  symptom_card: boolean;
  events: PlanEvent[];
  sample?: boolean; // invented ward patient kept in app/lib/nurse-fixture.ts, never from a note
};

export type PlansResponse = { version: number; clock: string; plans: SignedPlan[]; events?: PlanEvent[] };

export type GivenKind =
  | "oral_glucose" | "iv_dextrose" | "glucagon" | "insulin_given" | "insulin_held"
  | "meal_all" | "meal_some" | "meal_none" | "npo";
export type AlertReason = "glucose_below_4" | "symptoms" | "not_eating_insulin_due" | "other";

export const GIVEN_KINDS: Record<GivenKind, string> = {
  oral_glucose: "Oral glucose or carbohydrate",
  iv_dextrose: "IV dextrose",
  glucagon: "Glucagon",
  insulin_given: "Insulin given",
  insulin_held: "Insulin held",
  meal_all: "Meal eaten: all",
  meal_some: "Meal eaten: some",
  meal_none: "Meal eaten: none",
  npo: "Nothing by mouth"
};

export const ALERT_REASONS: Record<AlertReason, string> = {
  glucose_below_4: "Glucose below 4.0 mmol/L",
  symptoms: "Symptoms of a low",
  not_eating_insulin_due: "Not eating, insulin due",
  other: "Other"
};

// A `frequency` event's detail is `every:<hours>`, hours as a decimal (0.5 is 30 minutes).
export const MIN_CHECK_HOURS = 0.25;
export const MAX_CHECK_HOURS = 12;
export const parseFrequency = (detail: string): number | null => {
  const [key, value] = detail.split(":");
  const hours = Number.parseFloat(value);
  return key === "every" && Number.isFinite(hours) && hours >= MIN_CHECK_HOURS && hours <= MAX_CHECK_HOURS ? hours : null;
};
export const describeHours = (hours: number) => {
  const minutes = Math.round(hours * 60);
  const h = Math.floor(minutes / 60), m = minutes % 60;
  return h === 0 ? `${m} min` : m === 0 ? `${h} h` : `${h} h ${m} min`;
};

export const isReport = (detail: PlanEvent["detail"]): detail is SymptomReport =>
  typeof detail === "object" && detail !== null && "tapped" in detail && "ai" in detail;
export const isAmend = (detail: PlanEvent["detail"]): detail is AmendDetail =>
  typeof detail === "object" && detail !== null && "id" in detail && !("tapped" in detail);
