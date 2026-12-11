# Stage 2 frontend

Use Node.js 20.9+ and Python 3.10+. Use only the organizer’s Mrs. Gupta synthetic case or fictional inputs. The prototype stores the demo in browser memory. Review actions never issue prescriptions or send orders.

## Doctor view: plan flow (steps 1 and 2 of 4)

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

## Validation

From `app/`:

```sh
npm run lint
npm run typecheck
npm run build
cd doctor_backend
../.venv/bin/python -m unittest -v
```

The Python suite uses fictional data and a mocked Cohere client. Run it with any Python 3.10+ interpreter with NumPy installed.

The Doctor intake can also be cleared with **Patient intake → Start a new fictional intake**. The Doctor view presents a fixed, source-linked monitoring review prompt for documented diabetes and a separate medication review using the retrieved guideline context. The fixed prompt is a general guideline recommendation for clinician review, with individual monitoring decisions left to the clinician. The offline score is illustrative for every intake. A trained-model score requires the approved live handoff described above.
