# Doctor to nurse hand-off: the schema

For whoever builds the nurse view or the bedside card. It says what the doctor view publishes, how to read it, and how to send events back.

On `main` the app has the doctor view only. A working nurse list and bedside card built on this same schema are on the `nurse-view` branch, if you want something to compare against.

## How it flows

1. The doctor reads the note, makes choices and signs. The doctor page keeps its state on the server (`glycoguard-issue-pack/server.py`, in memory).
2. Your screen asks the server for the signed plans about once a second: `GET /api/plans`.
3. When something happens at the bedside or on the ward (a symptom tap, a call, a reading), your screen posts an event: `POST /api/event`.
4. The doctor page sees those events under "Since you signed". A reading of 3.9 or lower asks the doctor for a review.

The nurse view in `app/` (issue #8) reads and writes through the Next.js route `/api/ward`, which relays to this server (`PLAN_SERVER_URL`, default `http://127.0.0.1:8000`).

Nothing appears in `/api/plans` until the doctor has signed.

Run the server from `glycoguard-issue-pack` with `../.venv/bin/python server.py` (port 8000). To reach it from a phone or another laptop, start it with `HOST=0.0.0.0` and use the laptop's address.

## Read: `GET /api/plans`

```json
{
  "version": 7,
  "clock": "19:45",
  "plans": [
    {
      "patient": {"id": "gupta", "name": "Mrs. Gupta", "bed": "4", "age": 72},
      "tier": "high",
      "risk": {"probability": 0.059, "tier": "high"},
      "facts": {"egfr": 19, "eating_less": true, "admission_glucose": 4.3},
      "signed": {"at": "19:42"},
      "changes_pending": false,
      "medicines": [
        {"key": "insulin_basal", "drug": "Insulin glargine", "cls": "insulin_basal",
         "home_dose": "16 units once daily", "action": "reduce", "new_dose": "12 units once daily"},
        {"key": "metformin", "drug": "Metformin", "cls": "metformin",
         "home_dose": "500 mg twice daily (1,000 mg a day)", "action": "reduce", "new_dose": "500 mg a day"},
        {"key": "empagliflozin", "drug": "Empagliflozin", "cls": "sglt2",
         "home_dose": "10 mg once daily", "action": "continue", "new_dose": null}
      ],
      "testing": {"extra_checks": ["23:30", "02:30"], "protocol_on": true},
      "symptom_card": true,
      "events": [
        {"id": "a1b2c3d4", "patient": "gupta", "type": "symptom", "detail": "shaky", "at": "03:10"},
        {"id": "e5f6a7b8", "patient": "gupta", "type": "call", "detail": null, "at": "03:12"}
      ]
    }
  ],
  "events": [ ...every event for every patient, in order... ]
}
```

| Field | Meaning |
|---|---|
| `version` | Goes up by one on every change. If it has not changed since your last read, nothing has. |
| `clock` | The demo clock, `HH:MM`. Evening until the first symptom or call, then it jumps to 03:10. |
| `plans` | One entry per signed plan. Today that is at most one: the patient whose note the doctor read. |
| `tier` | `"high"` or `"routine"`. High means the risk is at or above the cut-off (5% for now, the team decides). |
| `risk` | The score (`probability`, 0 to 1) and the tier. The nurse worklist shows both (issue #8). The reasons and the raw inputs stay on the doctor view. |
| `facts` | `egfr`, `eating_less` and `admission_glucose` as read from the note, each `null` if the note did not say. |
| `signed.at` | When the doctor signed, `HH:MM`. |
| `changes_pending` | `true` while the doctor is editing after signing. The values you see may be that unsigned draft, so show "changes pending" if you show them. |
| `medicines[].action` | `"hold"`, `"reduce"` (the doctor changed the dose) or `"continue"`. |
| `medicines[].new_dose` | The dose the doctor set, only when `action` is `"reduce"`. Otherwise `null`. |
| `medicines[].cls` | Drug class: `insulin_basal`, `insulin_other`, `metformin`, `sglt2`, `dpp4`, `sulfonylurea`, `meglitinide`, `glp1`, `tzd`, `acarbose`. |
| `testing.extra_checks` | Extra overnight check times the doctor ordered. Empty for a routine patient or if the doctor unticked them. Never more than two. |
| `testing.protocol_on` | Whether the low-sugar protocol (Chapter 14) is on for this patient. |
| `symptom_card` | `true` if the patient is on insulin or a sulfonylurea, so gets the bedside card whatever the tier. |
| `events` (in a plan) | This patient's events, oldest first. See below. |
| `events` (top level) | Every event for every patient, so a screen that keeps its own sample patients can show what was posted about them. |

## Write: `POST /api/event`

```json
{"patient": "gupta", "type": "reading", "detail": "3.6"}
```

The server adds an `id` and the time (`at`) from the demo clock and returns the whole state. You do not need the response; your next `GET /api/plans` shows the event. The demo tool may pass `"at": "HH:MM"` to place a sample event in time; the clock does not move then.

| `type` | Sent by | `detail` |
|---|---|---|
| `symptom` | bedside | one of `shaky`, `sweaty`, `heart_pounding`, `very_hungry`, `confused`, `hard_to_wake` (the last two are severe) |
| `call` | bedside | none |
| `cancel_call` | bedside | none |
| `ack` | nurse ("On my way") | none |
| `reading` | nurse | the glucose value as text, for example `"3.6"` |
| `nurse_flag` | nurse (added a check) | none |
| `remove_flag` | nurse (removed the added check) | none |
| `seen` | nurse (tapped a row to mark its changes as seen) | none |
| `given` | nurse view in `app/` | one of `oral_glucose`, `iv_dextrose`, `glucagon`, `insulin_given:<units>`, `insulin_held`, `meal_all`, `meal_some`, `meal_none`, `npo` |
| `doctor_alert` | nurse view in `app/` | one of `glucose_below_4`, `symptoms`, `not_eating_insulin_due`, `other` |
| `frequency` | nurse view in `app/` (check frequency by judgement) | `every:<hours>`, hours as a decimal, for example `every:1.5` (0.5 is 30 minutes) |
| `symptom_report` | patient view in `app/` (issue #7) | the whole `SymptomReport` object from `app/lib/contracts.ts` |
| `report_ack` | nurse view in `app/` (acknowledged a report) | the report's `id` |
| `amend` | nurse view in `app/` (corrected one of the nurse's own entries) | `{"id": <event id>, "at": "HH:MM" (optional), "detail": ... (optional), "void": true (optional)}`. The original stays; readers apply the correction |

`seen` does not move the clock and does not show on the doctor page. A reading closes the call and the symptoms recorded before it. A reading of 3.9 or lower is a low (Chapter 16's number).

## Rules your screen has to keep

- The nurse view shows the score and the tier from `risk` (issue #8). `/api/plans` does not carry the reasons or the raw inputs, so use it and not `/api/state`.
- The bedside card shows no number, no tier, and never the words low risk or slight risk.
- Show nothing for a patient before the plan is signed.
- Required checks are never dropped silently. If the shift is overbooked, say so and let a person decide.
- The card adds to the call bell. It never replaces it.

The full list is in `glycoguard-issue-pack/AGENTS.md` and the screen-by-screen rules are in `glycoguard-issue-pack/SPEC.md`.

## What is not here yet

- Only one real plan exists (the note the doctor read). The other ward patients on the `nurse-view` branch are invented sample data that lives in the page.
- The server keeps everything in memory. Restarting it clears the plan and the events.
- No snapshot of the signed plan is kept while the doctor edits, which is why `changes_pending` exists.
- `GET /api/state` returns the doctor page's whole working state, including the risk number. It is for the doctor page; its shape can change without notice.
