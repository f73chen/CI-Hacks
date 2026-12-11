import type { AdmissionData, PredictionResult } from "./contracts";

const wait = () => new Promise<void>((resolve) => setTimeout(resolve, 650));

export async function predictAdmission(admission: AdmissionData): Promise<PredictionResult> {
  await wait();
  if (!admission.note.trim() && admission.glucose === null) {
    throw new Error("Enter an admission note or baseline glucose to run the demo.");
  }
  const missingInputs = [];
  if (!admission.note.trim()) missingInputs.push("Admission note");
  if (admission.glucose === null) missingInputs.push("Admission glucose (mmol/L)");
  if (admission.hospitalMedications === null) missingInputs.push("Documented medication administrations, hours 0–8");
  return { probability: 0.24, source: "Mock adapter · illustrative value", missingInputs, citations: [] };
}

export const suggestedQuestions = {
  doctor: ["What does this score mean?", "Which inputs are missing?"],
  patient: ["What is low blood sugar?", "What does this number mean?"]
};

export async function mockAssistant(role: "doctor" | "patient", question: string): Promise<string> {
  await wait();
  if (question.length > 300) throw new Error("Please shorten your question to 300 characters or fewer.");
  if (role === "doctor") {
    if (/missing|input/i.test(question)) return "Review the missing-input list in the assessment. A home medication list does not document what was given in hospital.";
    if (/risk|score|number/i.test(question)) return "The assessment shows a fixed demo probability for serum glucose below 4.0 mmol/L in the first 72 hours. It has no clinical calibration and cannot guide treatment.";
    return "This demo can explain the assessment and its missing inputs. Clinical questions need review by the care team.";
  }
  if (/number|risk|chance/i.test(question)) return "The example number shows how a chance of low blood sugar might be displayed. It cannot tell you what will happen during your stay.";
  if (/low blood sugar|glucose/i.test(question)) return "Low blood sugar means the amount of sugar in your blood has dropped too low. Your care team can tell you what your checks mean.";
  return "Bring this question to your care team. They can explain what applies to your stay.";
}
