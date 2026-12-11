// Hard-coded flags for the nurse worklist. Every rule is plain code over facts the row already has,
// never a model's confidence, and each one names its source. A flag is a prompt for the nurse; the
// hospital's own hypoglycaemia protocol stays in charge.
//
// Source: ANZCOR Guideline 9.2.9, First Aid Management of a Diabetic Emergency (approved 23 Nov 2024,
// current Sep 2026). Its levels match Diabetes Canada chapter 14 (2023): below 4.0 mmol/L is a low,
// 3.0 to 4.0 is an alert value, below 3.0 is clinically important hypoglycaemia (ANZCOR 4.1). The
// app cannot see unconsciousness, seizures or whether someone can swallow, so those ANZCOR branches
// cannot fire from here.
import type { SymptomId } from "./contracts";

export type FlagInput = {
  lastGlucose: number | null;             // mmol/L, the latest bedside reading or the admission value
  lastGlucoseAt: string | null;           // HH:MM of that reading, null when it is the admission value
  previousLow: { value: number; at: string } | null; // the reading before the last one, if it was a low
  minutesBetweenLows: number | null;      // minutes from previousLow to the last reading
  waitingSymptoms: SymptomId[];           // from reports no nurse has acknowledged
  onInsulinOrSulfonylurea: boolean;
  eating: "all" | "some" | "none" | "npo" | "less" | null;
};

export type Flag = { label: string; level: "red" | "warn"; why: string; source: string };

export const LOW_MMOL = 4.0;          // ANZCOR 2.1: low blood glucose is less than 4.0
export const SEVERE_MMOL = 3.0;       // ANZCOR 4.1: clinically important hypoglycaemia is below 3.0
export const RECHECK_MINUTES = 10;    // ANZCOR 2.3: if signs persist after 10 to 15 minutes, treat again; if no improvement, escalate

// ANZCOR 2.2 lists these among the signs of a low; the brain-related ones mean the low may already be
// affecting the person, so they are flagged red rather than left to the ordinary report tint.
const NEURO_SIGNS: SymptomId[] = ["confusion", "drowsiness", "slurred-speech", "vision-changes", "difficulty-concentrating"];

export const rules: { name: string; test: (input: FlagInput) => Flag | null }[] = [
  {
    name: "severe-low",
    test: ({ lastGlucose }) => lastGlucose !== null && lastGlucose < SEVERE_MMOL
      ? { label: "Severe low: treat now", level: "red", why: `${lastGlucose.toFixed(1)} mmol/L is below ${SEVERE_MMOL.toFixed(1)}`, source: "ANZCOR 9.2.9 §4.1" }
      : null
  },
  {
    name: "still-low",
    test: ({ lastGlucose, previousLow, minutesBetweenLows }) =>
      lastGlucose !== null && lastGlucose < LOW_MMOL && previousLow && minutesBetweenLows !== null && minutesBetweenLows >= RECHECK_MINUTES
        ? { label: "Still low after treatment: escalate", level: "red", why: `${previousLow.value.toFixed(1)} at ${previousLow.at}, then ${lastGlucose.toFixed(1)} ${minutesBetweenLows} min later`, source: "ANZCOR 9.2.9 §2.3" }
        : null
  },
  {
    name: "low",
    test: ({ lastGlucose, previousLow, minutesBetweenLows }) => lastGlucose !== null && lastGlucose >= SEVERE_MMOL && lastGlucose < LOW_MMOL
      && !(previousLow && minutesBetweenLows !== null && minutesBetweenLows >= RECHECK_MINUTES)
      ? { label: "Low: give carbohydrate, recheck in 15 min", level: "warn", why: `${lastGlucose.toFixed(1)} mmol/L is in the 3.0 to 4.0 alert range`, source: "ANZCOR 9.2.9 §4.1, §2.3" }
      : null
  },
  {
    name: "neuro-signs",
    test: ({ waitingSymptoms }) => {
      const signs = waitingSymptoms.filter((id) => NEURO_SIGNS.includes(id));
      return signs.length
        ? { label: "Check glucose now: possible low", level: "red", why: `Reported ${signs.join(", ")}; when unsure, treat as a low`, source: "ANZCOR 9.2.9 §2.2, §4.0" }
        : null;
    }
  },
  {
    name: "not-eating-on-insulin",
    test: ({ onInsulinOrSulfonylurea, eating }) => onInsulinOrSulfonylurea && (eating === "none" || eating === "npo")
      ? { label: "Not eating on insulin or SU", level: "warn", why: "Inadequate intake after the usual dose is a cause of a low", source: "ANZCOR 9.2.9 §2.1" }
      : null
  }
];

export function flagsFor(input: FlagInput): Flag[] {
  return rules.flatMap((rule) => { const flag = rule.test(input); return flag ? [flag] : []; });
}
