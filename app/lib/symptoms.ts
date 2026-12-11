import type { SymptomId } from "./contracts";

export type Symptom = { id: SymptomId; label: string; term: string; group: "main" | "more" };

// Diabetes Canada chapter 14 (2023), Table 1. The label is what the patient sees, and the term is the
// guideline's wording for the nurse. Keep the IDs and their order in step with patient_backend/symptoms.py.
export const symptoms: Symptom[] = [
  { id: "trembling", label: "Shaky", term: "Trembling", group: "main" },
  { id: "sweating", label: "Sweaty", term: "Sweating", group: "main" },
  { id: "palpitations", label: "Heart pounding", term: "Palpitations", group: "main" },
  { id: "hunger", label: "Very hungry", term: "Hunger", group: "main" },
  { id: "confusion", label: "Confused", term: "Confusion", group: "main" },
  { id: "drowsiness", label: "Very sleepy", term: "Drowsiness", group: "main" },
  { id: "anxiety", label: "Anxious", term: "Anxiety", group: "more" },
  { id: "nausea", label: "Nauseous", term: "Nausea", group: "more" },
  { id: "tingling", label: "Tingling", term: "Tingling", group: "more" },
  { id: "difficulty-concentrating", label: "Hard to focus", term: "Difficulty concentrating", group: "more" },
  { id: "weakness", label: "Weak", term: "Weakness", group: "more" },
  { id: "vision-changes", label: "Vision changes", term: "Vision changes", group: "more" },
  { id: "slurred-speech", label: "Trouble speaking", term: "Slurred speech", group: "more" },
  { id: "headache", label: "Headache", term: "Headache", group: "more" },
  { id: "dizziness", label: "Dizzy", term: "Dizziness", group: "more" }
];

export const symptomById = Object.fromEntries(symptoms.map((item) => [item.id, item])) as Record<SymptomId, Symptom>;
