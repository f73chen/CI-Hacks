import type { SignedPlan } from "./nurse-contracts";

// Invented ward patients for the nurse worklist (issue #8). Every value here is made up; none comes
// from a note or from HDN. They are already signed, so they appear beside the real plan from the
// server. Their events live on the server under these ids. The fixture goes once the server loads a
// sample ward at start-up (pack issue D3).
const signed = { at: "17:10" };

export const sampleWard: SignedPlan[] = [
  {
    patient: { id: "adeyemi", name: "Mr. Adeyemi", bed: "2", age: 68 },
    tier: "high",
    risk: { probability: 0.081, tier: "high" },
    facts: { egfr: 34, eating_less: true, admission_glucose: 5.2 },
    signed, changes_pending: false,
    medicines: [
      { key: "insulin_basal", drug: "Insulin detemir", cls: "insulin_basal", home_dose: "22 units at bedtime", action: "reduce", new_dose: "16 units at bedtime" },
      { key: "gliclazide", drug: "Gliclazide", cls: "sulfonylurea", home_dose: "80 mg twice daily", action: "hold", new_dose: null }
    ],
    testing: { extra_checks: ["23:30", "02:30"], protocol_on: true },
    symptom_card: true, events: [], sample: true
  },
  {
    patient: { id: "laurent", name: "Ms. Laurent", bed: "7", age: 41 },
    tier: "high",
    risk: { probability: 0.064, tier: "high" },
    facts: { egfr: 88, eating_less: false, admission_glucose: 13.8 },
    signed, changes_pending: false,
    medicines: [
      { key: "insulin_basal", drug: "Insulin glargine", cls: "insulin_basal", home_dose: "18 units daily", action: "continue", new_dose: null },
      { key: "insulin_other", drug: "Insulin lispro", cls: "insulin_other", home_dose: "6 units with meals", action: "continue", new_dose: null }
    ],
    testing: { extra_checks: ["23:30", "02:30"], protocol_on: true },
    symptom_card: true, events: [], sample: true
  },
  {
    patient: { id: "kowalski", name: "Mr. Kowalski", bed: "9", age: 77 },
    tier: "routine",
    risk: { probability: 0.031, tier: "routine" },
    facts: { egfr: 52, eating_less: null, admission_glucose: 7.9 },
    signed, changes_pending: false,
    medicines: [
      { key: "insulin_basal", drug: "Insulin glargine", cls: "insulin_basal", home_dose: "10 units daily", action: "continue", new_dose: null },
      { key: "metformin", drug: "Metformin", cls: "metformin", home_dose: "1,000 mg twice daily", action: "continue", new_dose: null }
    ],
    testing: { extra_checks: [], protocol_on: true },
    symptom_card: true, events: [], sample: true
  },
  {
    patient: { id: "nakamura", name: "Mrs. Nakamura", bed: "11", age: 59 },
    tier: "routine",
    risk: { probability: 0.012, tier: "routine" },
    facts: { egfr: 71, eating_less: false, admission_glucose: 9.4 },
    signed, changes_pending: false,
    medicines: [
      { key: "metformin", drug: "Metformin", cls: "metformin", home_dose: "500 mg twice daily", action: "continue", new_dose: null },
      { key: "sitagliptin", drug: "Sitagliptin", cls: "dpp4", home_dose: "100 mg daily", action: "continue", new_dose: null }
    ],
    testing: { extra_checks: [], protocol_on: false },
    symptom_card: false, events: [], sample: true
  }
];
