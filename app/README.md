# Stage 2 frontend

Use Node.js 20.9+ and Python 3.10+. Use only the organizer’s Mrs. Gupta synthetic case or fictional inputs. The prototype stores the demo in browser memory. Review actions never issue prescriptions or send orders.

## Doctor view: one for the whole product

`/doctor` now shows the doctor view served by [glycoguard-issue-pack/server.py](../glycoguard-issue-pack/server.py) (medicine suggestions, guideline sources, Sign), inside this app's shell. Start that server too: `cd glycoguard-issue-pack && python server.py` (port 8000). Set `NEXT_PUBLIC_DOCTOR_VIEW_URL` to its address if it runs elsewhere, or to `off` for the older note-and-risk screen described below. The nurse view here reads the plan signed there through `GET /api/plans`, and the patient view posts its reports to the same server (see "Nurse view: ward worklist" below and [docs/nurse-handoff.md](../docs/nurse-handoff.md)).

## Earlier doctor screen: plan flow (steps 1 and 2 of 4)

`/doctor` opens the plan flow from [glycoguard-issue-pack/](../glycoguard-issue-pack/AGENTS.md) (issue D2). Its look follows the team's Claude design, the "Doctor: review and sign" board: IBM Plex Sans and that board's colours, with fewer words. The other views share the palette and typeface but keep their earlier layouts.

Built so far:

1. **Note.** The Gupta note is prefilled. **Read note** runs `extract_note()`.
2. **Risk.** `predict()` scores the 22 inputs read from the note. The screen shows the probability, how many times the ward average it is, the three inputs that moved it most, the risk with insulin continued and held, and the inputs filled with a typical value.

Medicine suggestions, testing and Sign are step 3. Guideline sources are step 4.

```sh
cd app
npm ci
npm run dev -- --hostname 127.0.0.1
```

Open http://127.0.0.1:3000/admin, then **Load demo case → View as Doctor → Read note**.

- The Gupta note returns a saved reading with no Cohere call and no key. That reading is hand-made from the note ("Saved example" on screen) until someone runs `python doctor_backend/extract.py --refresh --save` with `CO_API_KEY` set.
- Any other note calls Cohere, which needs `CO_API_KEY` in the terminal that runs `npm run dev`, and a Python with the `cohere` package. The route uses `DOCTOR_PYTHON`, else a `.venv` in `app/` or the repo root, else `python3`. This call has not been checked end to end against a real key yet.
- The risk comes from [models/bedside_model.json](../models/bedside_model.json), made from the tracked `bedside_model.joblib` by `python models/joblib_to_json.py`. That script reads the file without running any code in it and checks it holds parameters only. `EXPORTED_MODEL_PATH` points `predict()` at another bedside JSON. The weights are from before the M1 leak fixes.
- What 0 and 1 mean for the model's `sex` input is not confirmed, so `SEX_CODES` in `doctor_backend/config.py` is unset and the model's median is used. For Mrs. Gupta that gives 5.9%. The other coding would give 5.7%.
- `python doctor_backend/plan.py` prints the unsigned plan. `fixtures/gupta_plan.json` is the same plan for the nurse and patient views to build against; `medicines` is empty until step 3.
- Tests: `cd doctor_backend && ../../.venv/bin/python -m unittest` (fictional text, the organizers' note and a mocked Cohere call).
- The earlier Doctor screen is still in `components/doctor.tsx` and `/api/doctor`, no longer routed. The sections below describe it, including its stricter rules for loading a model.

## Offline local preview

From the repo root:

```sh
cd app
npm ci
npm run dev -- --hostname 127.0.0.1
```

Open http://localhost:3000/admin. Choose **Load demo case → View as Doctor → Analyze & review medications**. Keep **Offline demo** selected. Check the illustrative assessment and expandable Diabetes Canada evidence, then accept, edit, or reject draft items. The offline flow uses standard-library Python, a fixed 24% example, locally checked source summaries, and scripted draft selection. It makes zero Cohere calls. Set `DOCTOR_PYTHON` to an absolute interpreter path if `python3` is unavailable.

Return to Admin to visit the existing Nurse and Patient views. Reset clears intake edits, results, observations, and review decisions. Reload starts a fresh session. Changes to intake mark the assessment stale and disable review until analysis is rerun. Bedside observations remain distinct from baseline intake.

## Live local preview

The tracked `bedside_model.joblib` has not been loaded. Its companion script builds quantile mappings from HDN and contains top-level training code. Live activation requires the Stage 1 owner's approved numeric bedside JSON, release approval for its contents, confirmed mappings and policies, and synthetic expected probabilities. The tracked joblib and script alone do not establish that handoff. Do not run the training script locally. This adapter supports the bedside JSON shape only.

Once the approved handoff is available, place the JSON and handoff in a local directory outside the repo. From the repo root:

```sh
cd app
python3 -m venv .venv
.venv/bin/python -m pip install -r ../requirements.txt 'numpy>=1.25,<3'
export DOCTOR_PYTHON="$PWD/.venv/bin/python"
export EXPORTED_MODEL_PATH=/absolute/path/to/approved-bedside-model.json
export DOCTOR_MODEL_HANDOFF=/absolute/path/to/owner-handoff.json
export DOCTOR_LIVE_ENABLED=1
.venv/bin/python doctor_backend/workflow.py index
npm ci
npm run dev -- --hostname 127.0.0.1
```

Set your event `CO_API_KEY` in the local server environment before building the index. Defaults are `COHERE_EMBED_MODEL=embed-v5.0-pro`, `COHERE_RERANK_MODEL=rerank-v5.0-pro`, and `COHERE_CHAT_MODEL=command-a-plus-05-2026`. Optional `DOCTOR_GUIDELINE_INDEX` sets the cache path. By default the cache is at `doctor_backend/.cache/index.json`. Rebuild after changing the corpus or embedding model. Unix activation is unnecessary when using the explicit interpreter path above. On Windows use `.venv/Scripts/python.exe` and the PowerShell process environment syntax.

The handoff JSON must identify the exact approved artifact with lowercase `sha256`, `approvedBy`, and `modelVersion`. It must supply `window` as `serum-glucose-below-4.0-mmol/L-hours-0-72`, `medicationPolicy` as `complete-classified-hours-0-8`, `missingPolicy` as `exported-medians`, `measurementUnits` as the mapping in `model.py` plus `lab_glur: mmol/L`, and `sexCodes` as the exact documented labels mapped to the owner's binary codes. Verify the medication taxonomy, window edges, measurement timings, units, and quantile mappings with the owner before enabling the service. The `syntheticVectors` array must have at least two entries, each with `inputs: { values, age, sex, meds }` and an independently computed `probability`. Here `values` maps the source feature names to measurements, `sex` uses the owner-confirmed numeric encoding, and `meds` contains binary `insulin` and `sulfonylurea`. The runner checks parity to an absolute tolerance of 1e-8 before scoring. Never put HDN patient rows in these files.

In Doctor, explicitly select **Live Stage 1 + Cohere** and confirm the complete documented hospital administration window only if it is known. Classify each documented medication for the model. Gupta’s home list cannot establish this window. Live mode stops when required inputs or approval are absent. Once scoring succeeds, retrieval or proposal failures leave the exact live probability visible. The model result never falls back automatically to the example score.

## Evidence and review boundaries

The local corpus contains compact paraphrases of relevant sections from the four organizer-linked Diabetes Canada chapters, with stable IDs and source links. It is a limited index, so it does not cover the full chapters. Live retrieval filters by applicable topics, embeds the query, ranks up to eight candidates by cosine similarity and reranks to at most five. Offline evidence uses local topic selection. No rerank cutoff is treated as clinical validation.

Cohere receives the validated synthetic intake, unchanged probability, and selected sources. It returns a structured draft. The server validates schema, medication identity, action, evidence ID, and exact source summary. A narrow rule currently supports only an insulin adjustment **review prompt** when the documented condition is consistent with the type 2 evidence. Conflicts and unsupported actions are reduced to insufficient information. Report text comes from validated intake, source summaries and fixed clinician-review wording. No replacement doses, treatment targets, causal estimates, or patient-facing recommendations are generated.

The app keeps the existing Next.js architecture and dependencies. The retrieval corpus, model adapter, and clinician review rules are provisional issue #3 implementation choices. DECISIONS.md still lists the team’s final model, mapping, retrieval and safety decisions as open.

## Patient symptom report (issue #7)

The Patient view lets the patient or family tell the nurse about low blood sugar symptoms from a phone-sized screen. It shows no risk score. Following mentor feedback (issue #25), it leads with the language choice and a large Speak button, and it uses very few words. English and Hindi switch every word on the screen. The Hindi is fixed text in `lib/patient-text.ts`, drafted by an AI and not yet checked by a fluent speaker. The taps, the words, and the two optional answers go into the shared demo state the moment the patient taps Send. Translation and matching then fill in the same report, so a slow or failed AI step never holds a report back. The nurse view reads `reports` from `useDemo()`, typed as `SymptomReport` in `lib/contracts.ts`. Admin shows each report under **Patient view AI**, so the hand-off can be checked before the nurse view exists.

Offline demo is the default and makes zero Cohere calls. It has fixed results only for the messages in `patient_backend/demo.py`. In offline demo, speech still records but returns a sample sentence, which the screen labels. For live mode, choose **Live Cohere** under **Patient view AI** in Admin, and start the server with the Cohere key in its environment:

```sh
cd app
export PATIENT_PYTHON=/absolute/path/to/python   # any Python 3.10+ with ../requirements.txt installed
export PATIENT_LIVE_ENABLED=1
npm run dev -- --hostname 127.0.0.1
```

`PATIENT_PYTHON` falls back to `DOCTOR_PYTHON`, then `python3`. Live mode makes these calls:

- Ticking cards from speech. As soon as the spoken words arrive, `/api/patient/match` runs a quick match and ticks the matching cards, which the patient can untick before sending. It uses Command A+ with a 512-token thinking cap and one attempt (32 of 34 right in a Dec 11 test, median 2.5 s, slowest 3.9 s). If it fails or takes over 10 s, the cards stay as they are, and the words are matched after sending instead. A kept card goes in `matched` with its quote, and a card the patient unticked is never added back.
- Speech, in English only. In Hindi the Speak button is hidden and the cards lead. Cohere Transcribe accepts flac, mp3, ogg, and wav, but browsers record webm or mp4, so the browser converts each recording to 16 kHz mono WAV first. Recordings stop at 30 seconds. `COHERE_TRANSCRIBE_MODEL` defaults to `cohere-transcribe-2.0`, which Cohere reports makes fewer English errors than `cohere-transcribe-03-2026`. Neither has Hindi.
- Hindi text, in Devanagari or English letters. `COHERE_TRANSLATE_MODEL` (default `north-small-translate-1.0`) translates it three times in parallel, and code keeps a reading that another one agrees with. If no two agree, the report carries a note with the other readings for the nurse. In testing, Hindi typed in English letters sometimes came back with the wrong symptom, and Devanagari didn't.
- Matching. `COHERE_CHAT_MODEL` (default `command-a-plus-05-2026`) matches the English text to the 15 symptoms in Diabetes Canada chapter 14 (2023), Table 1, with a quote for each. Code drops any match whose quote isn't in the text. Denied, past, and other people's symptoms aren't matched. Other complaints go under `other` with their quotes, with no triage. The model never sees the taps, and code sets `alsoTapped`.

`patient_backend/live_check.py` reruns the live checks on fictional messages, 3 runs each, in about 70 calls. On Dec 11 it got 39 of 39 matching runs and 12 of 12 translations right, with a median match time of 3.2 s and a slowest of 11.6 s. In an earlier 17-case test, Command A+ got 51 of 51 runs right, against 49 for North and 48 for Command A+ with a 256-token thinking cap, so matching uses Command A+ despite its 3 s wait.

## Nurse view: ward worklist (issue #8)

`/nurse` is one table of signed patients, read from the plan server in [glycoguard-issue-pack/server.py](../glycoguard-issue-pack/server.py) through the app route `/api/ward` (`PLAN_SERVER_URL`, default `http://127.0.0.1:8000`). The browser polls it about once a second and re-renders only when the server's `version` changes. Nurse actions post events to the same server, so the doctor's "Since you signed" panel sees them with no extra wiring. Nothing on the nurse screen edits a clinical value: rows come from the signed plan and from events.

Two terminals, from the repo root:

```sh
cd glycoguard-issue-pack && python3 server.py          # the plan store, port 8000
cd app && npm run dev -- --hostname 127.0.0.1 --port 3149
```

Open http://127.0.0.1:3149/admin, load the demo case, then **Nurse**. Mrs. Gupta joins the list once a plan for her is signed on the server; four invented patients marked "sample" (`lib/nurse-fixture.ts`) are always listed so the worklist reads like a ward. If the plan server is down, the header says so and the sample rows still show.

Each row: patient and bed, the 72-hour risk score with "N in 100" and the tier, insulin or sulfonylurea from the signed medicines' drug classes, eGFR, eating status (the nurse's latest meal entry, else the patient's own meal answer, else the admission note), last glucose with time since, next check, and reports from the bedside that no nurse has acknowledged yet. Rows with a waiting report sit first, then by score. Opening a row shows the signed medicines, four actions (record a reading, log what was given, alert the doctor, set how often to check in hours, 0.5 being 30 minutes), the reports, and the event log. A nurse's own entries can be corrected or removed from the log; a correction is an `amend` event and the original stays. A waiting report leaves the row only when a nurse acknowledges it or records a reading. The demo tool at the bottom sets the demo clock and places sample events in time; it never touches a clinical value.

The server side of this (also in this branch): `GET /api/plans` now carries `risk` and `facts`, every event has an `id`, `POST /api/event` accepts the new types `given`, `doctor_alert`, `frequency`, `symptom_report`, `report_ack` and `amend`, an optional `at` for the demo tool, and an object as `detail` for `symptom_report` and `amend`. [docs/nurse-handoff.md](../../docs/nurse-handoff.md) has the shapes.

Patient-to-server wiring (`demo-state.tsx`): `submitSymptomReport` posts `{"patient": "<signed plan's patient id>", "type": "symptom_report", "detail": <the SymptomReport>}` to `/api/ward?to=event` the moment the patient taps Send, and the AI completion posts `{"patient": ..., "type": "amend", "detail": {"id": "<event id>", "detail": <the completed SymptomReport>}}`. The browser copy in `reports` stays for the patient's "Sent" line and Admin's panel. If the plan server is down, the nurse view in the same browser still shows the report, marked "from this browser, not yet on the server". Red flags on a row come from the rules in `lib/nurse-rules.ts`; only the low-glucose rule (below 4.0 mmol/L) is in so far.

## Validation

From `app/`:

```sh
npm run lint
npm run typecheck
npm run build
cd doctor_backend
../.venv/bin/python -m unittest -v
cd ../patient_backend
../.venv/bin/python -m unittest -v
```

Both Python suites use fictional data and a mocked Cohere client. Run them with any Python 3.10+ interpreter with NumPy and the packages in ../requirements.txt installed.

The Doctor intake can also be cleared with **Patient intake → Start a new fictional intake**. The Doctor view presents a fixed, source-linked monitoring review prompt for documented diabetes and a separate medication review using the retrieved guideline context. The fixed prompt is a general guideline recommendation for clinician review, with individual monitoring decisions left to the clinician. The offline score is illustrative for every intake. A trained-model score requires the approved live handoff described above.
