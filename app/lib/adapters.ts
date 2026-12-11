import type { DoctorEvent, DoctorIntake, Draft, NoteReading, Plan, PlanEvent } from "./contracts";

const wait = () => new Promise<void>((resolve) => setTimeout(resolve, 650));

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

export async function runDoctorWorkflow(
  intake: DoctorIntake,
  mode: "demo" | "live",
  onEvent: (event: DoctorEvent) => void,
  signal: AbortSignal
) {
  const response = await fetch(`/api/doctor?mode=${mode}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(intake),
    signal
  });
  if (!response.ok || !response.body) {
    const data = await response.json().catch(() => null);
    throw new Error(data?.error ?? "Doctor workflow is unavailable.");
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let remaining = "";
  let completed = false;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const lines = (remaining + value).split("\n");
      remaining = lines.pop() ?? "";
      for (const line of lines.filter(Boolean)) {
        const event = JSON.parse(line) as DoctorEvent;
        if ("error" in event) throw new Error(event.error);
        if ("stage" in event && event.stage === "review") completed = true;
        onEvent(event);
      }
    }
    if (!completed) throw new Error("Doctor workflow ended before the proposal was ready.");
  } finally {
    await reader.cancel();
  }
}

// Plan flow: the note goes to extract_note(), then predict(), and comes back as a reading and an unsigned plan.
export async function draftPlan(note: string, signal: AbortSignal): Promise<Draft> {
  const response = await fetch("/api/plan?step=plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ note }),
    signal
  });
  const text = await response.text();
  let reading: NoteReading | null = null;
  let plan: Plan | null = null;
  let error = "";
  try {
    for (const line of text.split("\n").filter(Boolean)) {
      const event = JSON.parse(line) as PlanEvent;
      if ("error" in event) error = event.error;
      else if ("extraction" in event) reading = event;
      else if ("plan" in event) plan = event.plan;
    }
  } catch {
    throw new Error("The note could not be read.");
  }
  if (!reading) throw new Error(error || "The note could not be read.");
  return { reading, plan, planError: plan ? "" : error || "The risk could not be worked out." };
}
