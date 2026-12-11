import type { AdmissionData, Measurement, Patient } from "./contracts";

const source = "Organizer’s synthetic admission note";

function measurements(rows: string[][]): Measurement[] {
  return rows.map(([name, value, unit]) => ({ name, value, unit, source }));
}

export const patient: Patient = {
  name: "Mrs. Gupta",
  age: 72,
  sex: "Woman",
  diagnosis: "Acute decompensated heart failure",
  history: ["Type 2 diabetes", "Acute kidney injury on chronic kidney disease", "Hypertension", "Dyslipidemia", "Bilateral knee osteoarthritis"],
  labs: measurements([
    ["Hemoglobin A1c", "0.067", "fraction"], ["Creatinine", "234", "µmol/L"],
    ["Estimated GFR", "19", "mL/min/1.73 m²"], ["Hemoglobin", "108", "g/L"],
    ["White blood cell count", "8.7", "× 10⁹/L"], ["Platelet count", "248", "× 10⁹/L"],
    ["Sodium", "134", "mmol/L"], ["Potassium", "4.9", "mmol/L"], ["Chloride", "102", "mmol/L"],
    ["Bicarbonate", "21", "mmol/L"], ["Magnesium", "0.78", "mmol/L"], ["Calcium", "2.23", "mmol/L"],
    ["Albumin", "35", "g/L"], ["ALT", "28", "U/L"], ["High-sensitivity troponin", "42", "ng/L"],
    ["NT-proBNP", "4,850", "ng/L"]
  ]),
  vitals: measurements([
    ["Blood pressure", "158/86", "mmHg"], ["Heart rate", "96", "beats/min"],
    ["Respiratory rate", "24", "breaths/min"], ["Temperature", "36.7", "°C"],
    ["SpO₂ on room air", "89", "%"], ["SpO₂ on 2 L/min oxygen", "95", "%"], ["Weight", "78.4", "kg"]
  ]),
  homeMedications: [
    ["Ramipril", "10 mg PO", "Daily"], ["Amlodipine", "5 mg PO", "Daily"],
    ["Hydrochlorothiazide", "25 mg PO", "Daily"], ["Metformin", "500 mg PO", "Twice daily"],
    ["Insulin glargine", "16 units SC", "Daily"], ["Empagliflozin", "10 mg PO", "Daily"],
    ["Linagliptin", "5 mg PO", "Daily"], ["Atorvastatin", "40 mg PO", "Nightly"],
    ["Acetaminophen", "1,000 mg PO", "Three times daily as needed"], ["Vitamin D3", "25 µg PO", "Daily"]
  ].map(([name, dose, schedule]) => ({ name, dose, schedule, status: "reported" }))
};

export const admission: AdmissionData = {
  glucose: 4.3,
  hospitalMedications: null,
  note: "Progressive shortness of breath, leg swelling, and difficulty breathing when lying flat for one week. Weight increased by 4 kg over two weeks. Oral intake has been reduced for three days while usual home medications continued. No known drug allergies."
};

export const productName = "Glycemic Care";
