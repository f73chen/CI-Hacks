export type Role = "admin" | "doctor" | "nurse" | "patient";

export type Measurement = { name: string; value: string; unit: string; source: string };

export type Medication = {
  name: string;
  dose: string | null;
  schedule: string | null;
  status: "reported" | "administered" | null;
};

export type Patient = {
  name: string;
  age: number;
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
