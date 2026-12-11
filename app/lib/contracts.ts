export type Role = "admin" | "doctor" | "nurse" | "patient";

export type Measurement = { name: string; value: string; unit: string; source: string };

export type Medication = {
  name: string;
  dose: string | null;
  schedule: string | null;
  status: "reported" | "administered" | null;
  hour?: number | null;
  drugClass?: string | null;
};

export type Patient = {
  name: string;
  age: number | null;
  sex: string;
  diagnosis: string;
  history: string[];
  homeMedications: Medication[];
  labs: Measurement[];
  vitals: Measurement[];
};

export type AdmissionData = {
  note: string;
  glucose: number | null;
  hospitalMedications: Medication[] | null;
};

export type GuidelineCitation = { title: string; url: string; excerpt: string };

export type PredictionResult = {
  probability: number;
  mode?: "demo" | "live";
  assumptions?: string[];
  source: string;
  missingInputs: string[];
  citations: GuidelineCitation[];
};

export type ClinicalObservation = {
  id: string;
  glucose: number | null;
  unit: "mmol/L";
  time: string;
  note: string;
};

export type ChatMessage = { speaker: "user" | "assistant"; text: string };

export type DoctorIntake = AdmissionData & {
  patient: Patient;
  medicationWindowComplete: boolean;
};

export type Evidence = GuidelineCitation & { id: string; chapter: number; section: string; update: string };
export type ReviewAction = "continue" | "hold for clinician consideration" | "adjust for clinician consideration" | "insufficient information";
export type ReviewItem = {
  medication: string;
  status: string;
  action: ReviewAction;
  rationale: string;
  uncertainty: string;
  sources: string[];
  clinicianReview: true;
};
export type DoctorReport = {
  summary: string;
  interpretation: string;
  considerations: string[];
  missing: string[];
  monitoring: string[];
  items: ReviewItem[];
};
// Patient symptom report (issue #7). The nurse view reads these from the shared demo state.
// Symptom IDs use the terms in Diabetes Canada chapter 14 (2023), Table 1.
export type SymptomId =
  | "trembling" | "sweating" | "palpitations" | "hunger" | "confusion" | "drowsiness"
  | "anxiety" | "nausea" | "tingling" | "difficulty-concentrating" | "weakness"
  | "vision-changes" | "slurred-speech" | "headache" | "dizziness";

export type SymptomReport = {
  id: string;
  time: string;
  reporter: "patient" | "family" | null;
  tapped: SymptomId[];
  text: { original: string; language: "en" | "hi"; input: "typed" | "spoken"; english: string | null } | null;
  matched: { symptom: SymptomId; quote: string; alsoTapped: boolean }[];
  other: { quote: string }[];
  ateLastMeal: "all" | "some" | "none" | null;
  ai: "pending" | "done" | "failed";
  // Optional, added after the issue: short messages for the nurse, such as an offline demo label,
  // an AI failure, or Hindi translations that didn't agree.
  notes?: string[];
};

export type DoctorEvent =
  | { stage: "intake" | "model" | "retrieval" | "reasoning" | "review" }
  | { prediction: PredictionResult }
  | { evidence: Evidence[] }
  | { report: DoctorReport }
  | { error: string };

// Plan flow (issue pack). Field names follow the pack's AGENTS.md contract, so they stay snake_case.
export type DrugClass = "insulin_basal" | "insulin_other" | "metformin" | "sglt2" | "dpp4"
  | "sulfonylurea" | "meglitinide" | "glp1" | "tzd" | "acarbose";
export type HomeMed = { drug: string; cls: DrugClass; dose: string | null; frequency: string | null };
export type NoteFacts = {
  egfr: number | null; aki: boolean | null; eating_less: boolean | null; acutely_ill: boolean | null;
  admission_glucose: number | null; diabetes_type: 1 | 2 | null; missing: string[];
};
export type NoteExtraction = { inputs: Record<string, number | string | null>; home_meds: HomeMed[]; facts: NoteFacts };
export type NoteReading = {
  extraction: NoteExtraction;
  meta: { source: "fixture" | "saved" | "live"; seconds: number; quotes: Record<string, string>; flags: string[]; fallback?: string };
  labels: Record<string, string>;
  units: Record<string, string>;
};
export type Risk = {
  probability: number; times_ward_average: number; tier: "high" | "routine";
  reasons: { label: string; direction: "raises" | "lowers" }[];
  imputed: string[]; insulin_what_if: { continued: number; held: number };
};
export type PlanMedicine = {
  drug: string; cls: DrugClass; home_dose: string | null;
  action: "hold" | "reduce" | "continue" | "increase";
  dose_range: { low: number; high: number; unit: string } | null;
  why: string; source: { title: string; section: string; url: string; passage: string } | null;
  restart_when: string | null; doctor_choice: string | null;
};
export type Plan = {
  patient: { id: string; name: string; bed: string | null; age: number | null };
  risk: Risk; facts: NoteFacts; medicines: PlanMedicine[];
  testing: { extra_checks: string[]; protocol_on: boolean };
  signed: { by: string | null; at: string | null };
  events: { type: "symptom" | "call" | "ack" | "reading" | "nurse_flag"; at: string; by: string; detail: Record<string, unknown> }[];
};
export type PlanEvent = { stage: "extract" | "risk" | "done" } | NoteReading | { plan: Plan } | { error: string };
// What one click on "Read note" returns. The plan is null when the note was read but the risk could not be worked out.
export type Draft = { reading: NoteReading; plan: Plan | null; planError: string };
