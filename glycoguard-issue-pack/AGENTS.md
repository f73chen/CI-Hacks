# GlycoGuard: instructions for teammates and coding agents (Codex, Claude)

Read this file before working on any issue. If an issue and this file disagree, this file wins; fix the issue.

## What we are building

A tool used when a patient with diabetes is admitted to hospital. It estimates the risk of low blood sugar
(glucose under 4.0 mmol/L in the first 72 hours) and turns that into one signed plan, seen three ways:

1. **Doctor** pastes the admission note, sees the risk and why, confirms next steps in testing and treatment, signs.
2. **Nurse** gets a ranked worklist built from signed plans, with extra glucose checks for high-risk patients.
3. **Patient and family** get a picture-based symptom card and a "Call my nurse" button.
4. Symptoms, calls and readings flow back to the nurse's queue and the doctor's screen.

The demo case is Mrs. Gupta (see `fixtures/gupta_note.txt`). Phase 1 (doctor view) must work end to end
before phase 2 (nurse logic) or phase 3 (connecting them). If time runs short, cut phase 3 first, then phase 2.

## The mock-up is the target

`mockup/` holds the three views, working, on sample data, and `mockup/logic.js` holds the exact decision logic.
`SPEC.md` says the same in words. Build to them. Do not redesign the screens, rename fields, or change what
`logic.js` returns. `START_HERE.md` gives the order for replacing sample data with real data.

## Rules that must never be broken

- **The AI suggests, with sources; the doctor decides.** For each medicine, guideline search retrieves the passages that bear on it and the language model suggests hold, reduce or continue from them, with one sentence why. Code checks the answer (`rag/recommend.py`): the suggestion must cite a retrieved passage, and a dose is kept only if a cited passage states that number. The doctor sees the cited passages and can change every choice.
- **If the AI step cannot run** (no index, no key, a failed call), the typed-in dose table (Chapter 13, Table 2) gives the suggestion instead.
- **No insulin amount is ever suggested, and Hold is never offered for an insulin.** The four guidelines say a reduction may be needed but give no number, so the doctor types the dose. Code enforces both, whatever the model answers.
- **Where passages point in different directions, the AI is told to choose the more cautious action and say so.** When its suggestion differs from the dose table, the screen says what the table alone would say.
- **Use each rule's own cut-off for a low.** Chapter 16: 3.9 or lower. Chapter 14: under 3.9. The model's label and the order sets: under 4.0.
- **No citation, no suggestion.** If the AI cites none of the retrieved passages, show "No guideline support found" and preselect nothing.
- **Only hold, reduce, continue or increase existing diabetes drugs.** Never suggest starting a new drug.
- **Never suggest stopping basal insulin entirely in type 1 diabetes.**
- **The doctor signs.** Nothing reaches the nurse or patient views until a plan is signed. Changes after admission are new drafts that need a new signature.
- **The risk number appears on the doctor and nurse views.** The nurse worklist in `app/` shows the score with the tier (issue #8). The patient view shows no number and no tier.
- **Never tell a patient or family they are at low or slight risk.**
- **The symptom card goes to every patient on insulin or a sulfonylurea**, whatever their tier.
- **Required checks are never dropped silently.** Routine checks, signed extra checks and nurse-added checks stay on the list. If the shift is overbooked, flag it; a person decides.
- **The app adds to the hospital's call bell and emergency process; it never replaces them.** The patient card says so.
- **No patient data leaves Health Data Nexus (HDN).** Only the exported model and aggregate statistics. Every ward patient other than Mrs. Gupta is invented and labelled as sample data.

## Shared contract

Every view reads and writes one object, the plan. Do not rename fields without updating this file and telling the team.

```json
{
  "patient": {"id": "gupta", "name": "Mrs. Gupta", "bed": "4", "age": 72},
  "risk": {
    "probability": 0.0,
    "times_ward_average": 0.0,
    "tier": "high | routine",
    "reasons": [{"label": "Admission glucose 4.3", "direction": "raises | lowers"}],
    "imputed": ["urea"],
    "insulin_what_if": {"continued": 0.0, "held": 0.0}
  },
  "facts": {
    "egfr": 19, "aki": true, "eating_less": true, "acutely_ill": true,
    "admission_glucose": 4.3, "diabetes_type": 2, "missing": ["urea"],
    "to_confirm": [{"id": "ch16_stop_non_insulin", "question": "Does the stop rule for non-insulin drugs apply?",
                    "note_quotes": ["Her oral intake has been reduced over the past 3 days"], "answer": null}]
  },
  "medicines": [{
    "drug": "Insulin glargine", "cls": "insulin_basal", "home_dose": "16 units daily",
    "action": "hold | reduce | continue | null",
    "status": "suggested | doctor_choice | waiting_for_confirmation",
    "dose_limit": "at most 500 mg a day, or null",
    "passages": [{"source": "Ch 13, Table 2", "quote": "exact words stored with the rule"}],
    "why": "one sentence",
    "source": {"title": "", "section": "", "url": "", "passage": ""},
    "restart_when": null,
    "doctor_choice": null
  }],
  "testing": {"extra_checks": ["23:30", "02:30"], "protocol_on": true},
  "signed": {"by": null, "at": null},
  "events": [{"id": "8 hex chars", "type": "symptom | call | cancel_call | ack | reading | nurse_flag | remove_flag | seen | given | doctor_alert | frequency | symptom_report | report_ack | amend", "at": "HH:MM", "detail": "short text, or an object for symptom_report and amend"}]
}
```

Function signatures (Python). Keep them pure where possible so they can be tested without the UI.

| Function | Owner issue | In | Out |
|---|---|---|---|
| `predict(inputs)` | M2 | dict of the 26 bedside inputs, missing as `None` | the `risk` block |
| `extract_note(note_text)` | C1 | admission note text | `{"inputs", "home_meds", "facts"}` |
| `cite(query, k=2)` | C2 | search text | list of `{"title", "section", "url", "passage"}`; empty means no support |
| `explain(medicine, facts)` | C3 | one medicine decision | `{"why", "source", "sources"}`; `section` says which part of the guideline |
| `decide_meds(home_meds, facts, tier)` | D1 | extracted medicines and facts | list for `medicines` (no `why` wording yet) |
| `build_plan(note_text)` | D2 | admission note text | unsigned plan |
| `sign_plan(plan, doctor, choices)` | D3 | plan and the doctor's edits | signed plan |
| `add_event(plan_id, event)` | D3 | one event | updated plan |
| `rank_queue(plans, now, staffing)` | N1 | signed plans | ordered worklist |

Drug classes for `cls`: `insulin_basal`, `insulin_other`, `metformin`, `sglt2`, `dpp4`, `sulfonylurea`, `meglitinide`, `glp1`, `tzd`, `acarbose`.

Symptom ids on the mock-up's bedside card: `shaky`, `sweaty`, `heart_pounding`, `very_hungry`, `confused`, `hard_to_wake`. The last two are severe. The patient report (issue #7) and the nurse view in `app/` (issue #8) use chapter 14's fifteen ids from `app/lib/symptoms.ts` instead, carried in `symptom_report` events.

## Config: one file, no magic numbers elsewhere

Values marked TEAM DECIDES are placeholders. Change them in `config.py` only.

| Name | Value | Note |
|---|---|---|
| `WARD_AVERAGE_RISK` | 0.025 | 130 lows in 5,192 stays |
| `EXTRA_CHECK_CUTOFF` | 0.05 | TEAM DECIDES. Risk at or above this is tier `high` and gets extra checks |
| `MAX_EXTRA_CHECKS_PER_NIGHT` | 2 | TEAM DECIDES. Cap per patient |
| `EXTRA_CHECK_TIMES` | ["23:30", "02:30"] | Placeholder until the hour-of-first-low histogram (M5) |
| `MINUTES_PER_CHECK` | 5 | TEAM DECIDES |
| `SPARE_MINUTES_PER_NURSE` | 20 | TEAM DECIDES |
| `ESCALATE_AFTER_MINUTES` | 5 | TEAM DECIDES. Hospital policy in real life |
| `COHERE_TIMEOUT_SECONDS` | 20 | Fall back to the cached result after this |

## Model facts (use these words in the UI and pitch)

- 2.5% of stays have a low. The main model's cross-validated AUROC is about 0.65; the 26-input bedside model's is 0.62. Both figures are from before the leak fixes in M1.
- The score is calibrated: the top fifth of scores had a 5.0% rate of lows and held about 40% of all lows.
- So a high score means roughly 1 in 20. It decides who gets extra checks. It does not justify a medicine change by itself.
- The demo uses the bedside model (inputs come from the note). The submission uses the main model.

## How to work an issue

1. Read the issue's **Contract** and **Done when** first. Build to those, nothing more.
2. Work against `fixtures/` until the real function lands. Never block on another issue.
3. Touch only the files the issue names. If you need a contract change, stop and say so in the issue.
4. Add or update a test for each **Done when** line that can be tested.
5. Steps marked **HUMAN ONLY** need Health Data Nexus or a person in the room. Agents: prepare the code and stop there.
6. Paths in issues are suggestions. Match the repository's existing layout if it differs.

## Open questions for a mentor

- On a general medicine ward, who sets how often a diabetic patient's glucose is checked?
- Can a nurse add checks on her own judgement or under a protocol?
- Does a symptom report need a new order, or does the low-sugar protocol cover a check right away?
- Does "eating less for 3 days" count as irregular eating for the Chapter 16 stop rule?
- Should "confused" and "hard to wake" interrupt the nurse like a call?
