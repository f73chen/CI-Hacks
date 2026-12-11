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
export type DoctorEvent =
  | { stage: "intake" | "model" | "retrieval" | "reasoning" | "review" }
  | { prediction: PredictionResult }
  | { evidence: Evidence[] }
  | { report: DoctorReport }
  | { error: string };
