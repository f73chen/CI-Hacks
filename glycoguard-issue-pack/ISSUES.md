# GlycoGuard issues

Nineteen issues for four people. Start with S0 together, then work in parallel. Labels: `must` before `stretch`; `phase-1` before `phase-2` before `phase-3`.

| Issue | Owner | Labels |
|---|---|---|
| [S0] Agree the plan contract, add AGENTS.md, config and fixtures | Person 3 | phase-1,must,start-here |
| [M1] Fix label leaks in the training script and rerun | Person 1 | model,must |
| [M2] Export the bedside model and write predict() | Person 1 | model,phase-1,must |
| [M3] Mrs. Gupta's model inputs and her number | Person 1 | model,phase-1,must |
| [M4] Friday 8:45 am: evaluate on the test set and submit the PNG | Person 1 | model,must,human-only |
| [M5] Export aggregate numbers for the pitch and the check schedule | Person 1 | model,stretch,human-only |
| [C1] extract_note(): admission note to model inputs, medicines and facts | Person 2 | cohere,phase-1,must |
| [C2] Guideline index and cite() over the four Diabetes Canada guidelines | Person 2 | cohere,phase-1,must |
| [C3] explain(): one cited sentence per decision, naming the part of the guideline | Person 2 | cohere,phase-1,must |
| [C4] Guideline question box on the doctor view | Person 2 | cohere,stretch |
| [D1] Rule table and decide_meds() ladder | Person 3 | doctor,phase-1,must |
| [D2] build_plan() and the doctor screen | Person 3 | doctor,phase-1,must |
| [D3] Sign-off, plan store and add_event() | Person 3 | doctor,phase-2,must |
| [D4] Doctor screen shows overnight events and drafts a change | Person 3 | doctor,phase-3,stretch |
| [N1] rank_queue(): ranking, cut-off, cap and priorities | Person 4 | nurse,phase-2,must |
| [N2] Nurse screen: worklist, add a check, change badges, "On my way" | Person 4 | nurse,phase-2,must |
| [P1] Patient and family card: symptoms, call nurse, status | Person 4 | patient,phase-2,must |
| [X1] Demo ward, script, cached run and recorded backup | Person 4 | demo,must |
| [X2] Pitch slides: hook, model, limits, impact | Person 1 | demo,must |

---

# [S0] Agree the plan contract, add AGENTS.md, config and fixtures

Labels: `phase-1,must,start-here`

Read `AGENTS.md` first. Owner: Person 3: doctor view.

## Context
Three views are being built at once by four people and by coding agents. They only fit together if everyone builds to one plan object and one config file. This is the first 15 minutes, with all four people.

## Do
- Add `AGENTS.md` and `CLAUDE.md` from the issue pack to the repository root.
- Add `config.py` with every value in the AGENTS.md config table.
- Add `fixtures/gupta_note.txt`: the admission note text from the challenge PDF (pages 5 to 7).
- Add `fixtures/gupta_plan.json`: a hand-written plan in the contract's shape, with her four diabetes drugs (metformin hold, empagliflozin hold, insulin glargine reduce 8 to 13 units, linagliptin continue) and a placeholder probability.
- Walk the team through the contract once. Record any field changes in AGENTS.md.

## Contract
The JSON shape and function table in AGENTS.md.

## Done when
- [ ] `AGENTS.md`, `CLAUDE.md`, `config.py`, `fixtures/gupta_note.txt` and `fixtures/gupta_plan.json` are on the main branch.
- [ ] `fixtures/gupta_plan.json` loads as valid JSON and has every top-level key in the contract.
- [ ] All four people have said yes to the contract in this issue.

## Not in scope
Any real logic.

## Depends on
Nothing.

## Blocks
Every other issue.

---

# [M1] Fix label leaks in the training script and rerun

Labels: `model,must`

Read `AGENTS.md` first. Owner: Person 1: model and submission.

## Context
The v2 run still lets information about a low leak into the inputs. Bedside glucose (`w0_lab_glpoc`) shows up in its top inputs, and the leakage guard passed only because it uses the same word list. Judges will ask about this.

## Do
- Line 36: set `GLU_WORDS = ("glu", "glpoc", "hypo", "dextr")`.
- Drop glucagon `raw_med_68_22_12`. Check what `raw_med_92_12_00` contains and drop it if it is glucagon.
- Check `w0_in_out_siv23and13` against the GIM data dictionary. If it is an IV dextrose mix, drop it; the `dextr` filter misses it.
- Compute `n_meds_total` after these removals.
- Decide with the team whether to drop the process inputs (names ending `_measured`, names starting `ord_`). The S3 set already does this; expect about 0.02 lower AUROC.
- Extend the leakage guard so it fails on each of the names above.
- **HUMAN ONLY:** rerun in HDN and paste the new results table and calibration table into this issue.
- Reconcile the variables sheet with the run: the sheet says logistic regression with Platt recalibration, 659 inputs, AUROC 0.653; the log chose a blend, 661 inputs, 0.665, no recalibration.

## Contract
Outputs: `outputs/test_predictions_v2.csv` with columns `encounter_num,predicted_probability`, the model file, and the results CSV.

## Done when
- [ ] The guard asserts fail if any glucose, glucagon or dextrose input is present.
- [ ] New cross-validated AUROC, Brier score and calibration-by-fifth table are posted here.
- [ ] The variables sheet matches what was actually run.
- [ ] AGENTS.md model facts are updated with the new numbers.

## Not in scope
The bedside model (M2).

## Depends on
Nothing.

## Blocks
M4, M5, X2.

---

# [M2] Export the bedside model and write predict()

Labels: `model,phase-1,must`

Read `AGENTS.md` first. Owner: Person 1: model and submission.

## Context
The doctor view needs a risk for one patient from an admission note. The 26-input bedside model does this and runs on a laptop. It leaves out metformin, DPP-4, SGLT2 and steroids on purpose, so it cannot score those drug choices.

## Do
- Retrain the bedside model after the M1 fixes and export it (joblib) with its imputer medians, `GLUR_LO`, and the meaning of `sex` 0 and 1.
- Write `predict(inputs)` in `model/predict.py`. Missing inputs arrive as `None`; fill them with the model's medians and list them in `imputed`.
- Build the engineered inputs inside `predict` (`glur_low`, `insulin_x_cr`, `insulin_x_lowalb`, `sulfonylurea_x_cr`) so callers pass only raw values.
- `reasons`: the three inputs with the largest absolute contribution (weight times standardized value), skipping imputed ones, each with a plain-language label and a direction.
- `insulin_what_if`: the probability with `med_insulin` set to 1 and to 0, interactions recomputed.
- `tier`: `high` when probability is at or above `EXTRA_CHECK_CUTOFF`, otherwise `routine`. `times_ward_average`: probability divided by `WARD_AVERAGE_RISK`.

## Contract
Returns the `risk` block in AGENTS.md. No network calls. Loads in under a second.

## Done when
- [ ] `predict` returns every key of the `risk` block for the M3 fixture.
- [ ] A test covers: all inputs present, one input missing, and the two what-if values differing when insulin flips.
- [ ] Probabilities are between 0 and 1 and the same inputs always give the same output.
- [ ] A short docstring states the units expected for each input.

## Not in scope
Any Cohere call. Any UI.

## Depends on
S0. M1 for the final weights (use the current export until then).

## Blocks
D2, M3.

---

# [M3] Mrs. Gupta's model inputs and her number

Labels: `model,phase-1,must`

Read `AGENTS.md` first. Owner: Person 1: model and submission.

## Context
The challenge requires a predicted probability for Mrs. Gupta from her admission note. Two inputs need a team rule before her number is reproducible.

## Do
- Create `fixtures/gupta_inputs.json` with the 26 bedside inputs from her note: age 72, female, glucose 4.3, creatinine 234, albumin 35, hemoglobin 108, white cells 8.7, platelets 248, sodium 134, potassium 4.9, chloride 102, bicarbonate 21, magnesium 0.78, calcium 2.23, heart rate 96, systolic pressure 158, respiratory rate 24, temperature 36.7.
- Urea is not in her note: pass `None` so it is imputed and shown as missing.
- Oxygen saturation has two readings (89% on room air, 95% on oxygen). Pick the rule that matches how the training data recorded it, and write the rule in this issue.
- `med_insulin`: it is the order the doctor is about to write. Record both what-if values, and use `continued` as the headline number.
- Run `predict` and paste her probability, tier, reasons and both what-if values here.

## Contract
Input names match the bedside model's variable list.

## Done when
- [ ] `fixtures/gupta_inputs.json` exists and `predict` runs on it.
- [ ] Her probability and reasons are posted in this issue and copied into `fixtures/gupta_plan.json`.
- [ ] The oxygen and urea rules are written down.

## Not in scope
Changing the model.

## Depends on
M2.

## Blocks
D2, X1, X2.

---

# [M4] Friday 8:45 am: evaluate on the test set and submit the PNG

Labels: `model,must,human-only`

Read `AGENTS.md` first. Owner: Person 1: model and submission.

## Context
This is the scored prediction task. Test labels and the evaluation script arrive at 8:45 am on Friday December 11. The test set must not be used before then.

## Do
- **HUMAN ONLY.** Generate a predicted probability for every `encounter_num` in the test data with the final main model.
- Save a two-column CSV named `encounter_num, predicted_probability`.
- Run the organizers' evaluation script with the test labels file as input and save the output PNG.
- Rename the PNG with every member's last name and `diabetes`, for example `JonesKrishnanWenRoberts_diabetes.PNG`.
- Upload it to the organizers' Google Drive folder.

## Contract
CSV: one row per test encounter, no missing probabilities.

## Done when
- [ ] The PNG is in the Drive folder with the right filename.
- [ ] The row count of the CSV equals the number of test encounters (272 in the v2 run).
- [ ] The AUROC and calibration from the PNG are posted here for the pitch.

## Not in scope
Retraining after seeing test labels.

## Depends on
M1.

## Blocks
X2.

---

# [M5] Export aggregate numbers for the pitch and the check schedule

Labels: `model,stretch,human-only`

Read `AGENTS.md` first. Owner: Person 1: model and submission.

## Context
Aggregates are the only thing besides the model that can leave HDN. They ground the pitch and set the extra-check times. Confirm with an organizer that exporting aggregates is allowed before copying anything out.

## Do
- **HUMAN ONLY.** Share of lows in each fifth of predicted risk, after the M1 fixes.
- Hour of first low in hours 0 to 72, as a histogram. Use bedside glucose times for this; the label uses serum glucose, whose timing follows blood draws.
- Hours since the previous glucose reading at the time of each first low.
- Rate of lows for patients given insulin with creatinine above the cohort's upper quartile, against everyone else.
- Post the numbers here and update `EXTRA_CHECK_TIMES` in `config.py` if the histogram supports different times.

## Contract
Counts and percentages only. No row-level data.

## Done when
- [ ] An organizer has confirmed aggregates may be exported.
- [ ] The four numbers above are posted here.
- [ ] `config.py` extra-check times are confirmed or changed, with one line saying why.

## Not in scope
Anything patient-level.

## Depends on
M1.

## Blocks
X2.

---

# [C1] extract_note(): admission note to model inputs, medicines and facts

Labels: `cohere,phase-1,must`

Read `AGENTS.md` first. Owner: Person 2: Cohere.

## Context
The mentor's rule: a clinician will not type 26 numbers or answer questions. The doctor pastes the note and Cohere reads it. In earlier tests this call took 12 to 31 seconds and sometimes looped for minutes.

## Do
- Write `extract_note(note_text)` in `cohere_tools/extract.py` using Cohere structured output (a JSON schema), temperature 0.
- `inputs`: the bedside model's raw inputs with units normalised. A value that is not in the note is `None`. Never guess.
- `home_meds`: one entry per home diabetes drug with `drug`, `cls` (from the AGENTS.md class list), `dose`, `frequency`. Ignore non-diabetes drugs.
- `facts`: `egfr`, `aki`, `eating_less`, `acutely_ill`, `admission_glucose`, `diabetes_type`, and `missing` (names of inputs not found).
- Validate after the call: numbers inside plausible ranges, every `cls` in the allowed list. On a validation failure, retry once, then raise a clear error.
- Cache results on disk keyed by a hash of the note. After `COHERE_TIMEOUT_SECONDS`, return the cached result if there is one.
- Commit the cached result for `fixtures/gupta_note.txt` so the demo never waits.

## Contract
Returns `{"inputs": {...}, "home_meds": [...], "facts": {...}}` as in AGENTS.md.

## Done when
- [ ] On the Gupta note it returns four diabetes drugs with classes `metformin`, `insulin_basal`, `sglt2`, `dpp4`.
- [ ] On the Gupta note `facts` has `egfr` 19, `aki` true, `eating_less` true, `acutely_ill` true, `admission_glucose` 4.3, and `missing` contains urea.
- [ ] With the network off, the Gupta note still returns from cache in under a second.
- [ ] A test runs the validation on a deliberately broken response.

## Not in scope
Choosing any medicine action. Calling the model.

## Depends on
S0.

## Blocks
D2.

---

# [C2] Guideline index and cite() over the four Diabetes Canada guidelines

Labels: `cohere,phase-1,must`

Read `AGENTS.md` first. Owner: Person 2: Cohere.

## Context
Every decision on the doctor view must show which part of which guideline supports it. The sources are the four Diabetes Canada guidelines linked in the challenge document. Starter code is in `rag/` and passes its offline tests, but it has never run against the real pages or a real Cohere key.

## Do
- Check the four URLs in `rag/sources.json` against the links in the challenge PDF and fix any that differ. To use local copies, save each guideline as `docs/guidelines/<id>.pdf` or `.html`; local files win over downloads.
- `pip install -r rag/requirements.txt`, set `COHERE_API_KEY`, then run `python -m rag.build_index` from the repository root. It downloads, splits by heading, embeds with Cohere Embed and saves `rag/index/`.
- If your key does not have the default models, set `COHERE_EMBED_MODEL`, `COHERE_RERANK_MODEL` and `COHERE_CHAT_MODEL`.
- Open `rag/index/chunks.json` and check the `section` labels read like real parts of the guideline (for example "Recommendations" or a named subsection). Fix `sections_from_html` in `rag/ingest.py` if the site's markup breaks them.
- Try `python -m rag.cite "..."` with five queries that should match and five nonsense ones, then set `RAG_MIN_SCORE` so the nonsense ones return nothing.
- Run `cite` on every rule's `search_text` from D1. List here any rule with no support in the four guidelines; the team then decides whether to add Appendix 7 and Appendix 8 as extra sources or show "no support found".
- Commit `rag/index/` and the downloaded copies so the demo works offline.

## Contract
`cite(query, k=2)` returns a list of `{"title", "section", "url", "passage", "score"}`. `section` is the heading path inside the guideline; `passage` is a one or two sentence excerpt. Empty list means no support found.

## Done when
- [ ] `python -m pytest tests/test_rag_offline.py` passes.
- [ ] `python -m rag.build_index` reports passages for all four guidelines.
- [ ] A query about treating a low reading returns a passage from the hypoglycemia guideline with a sensible `section`.
- [ ] A nonsense query returns an empty list.
- [ ] The rules with no support in the four guidelines are listed in this issue.

## Not in scope
Wording explanations (C3).

## Depends on
S0.

## Blocks
C3, C4, D1.

---

# [C3] explain(): one cited sentence per decision, naming the part of the guideline

Labels: `cohere,phase-1,must`

Read `AGENTS.md` first. Owner: Person 2: Cohere.

## Context
The rule table says what to do. The doctor also needs one plain sentence saying why, with the guideline, the part of it, and a short excerpt. Starter code is in `rag/explain.py`; it uses Cohere chat grounded on the retrieved passages and reads back which passages the model cited.

## Do
- Run `explain` on Mrs. Gupta's four medicine decisions with a real key and paste the four results here.
- Check the `citations` handling in `CohereBackend.chat` (`rag/backends.py`) against a real response: `cited_by_model` should be true for the passage the sentence relies on.
- Keep the guards: no retrieved passage means "No support found in the four guidelines"; a sentence containing a number that is not in the facts, the home dose or the passages is replaced by the rule's `short_reason`.
- On the doctor screen show, per medicine: the sentence, then the guideline title, the part (`section`), the excerpt and the link.
- Results are cached in `rag/explain_cache.json`. Commit the cache for the Gupta case so the demo is instant.

## Contract
`explain(medicine, facts)` returns `{"why", "source", "sources"}`. Each source has `title`, `section`, `url`, `passage` and `cited_by_model`.

## Done when
- [ ] For Mrs. Gupta's four decisions, each has either a source with a `section` or the no-support sentence.
- [ ] No explanation contains a dose or a drug that the rule table did not produce.
- [ ] With the network off, the four Gupta explanations still return from cache.
- [ ] `python -m pytest tests/test_rag_offline.py` passes.

## Not in scope
Deciding actions. Patient-facing wording.

## Depends on
C2. D1 for real decisions (use `fixtures/gupta_plan.json` until then).

## Blocks
D2.

---

# [C4] Guideline question box on the doctor view

Labels: `cohere,stretch`

Read `AGENTS.md` first. Owner: Person 2: Cohere.

## Context
A small extra for the Cohere score: the doctor can ask a question and get an answer drawn only from the indexed guidelines.

## Do
- Write `ask_guidelines(question)`: retrieve with `cite(question, k=4)`, answer with Cohere chat grounded on those passages, return the answer with its sources.
- If nothing is retrieved, answer "The guidelines I have don't cover that."
- Refuse questions asking for a specific dose for this patient; point to the medicine table instead.

## Contract
Returns `{"answer": str, "sources": [...]}`.

## Done when
- [ ] A question about treating a low reading returns an answer citing Chapter 14.
- [ ] An off-topic question returns the not-covered sentence.
- [ ] Pre-run two demo questions and cache them.

## Not in scope
Anything that changes the plan.

## Depends on
C2.

## Blocks
Nothing.

---

# [D1] Rule table and decide_meds() ladder

Labels: `doctor,phase-1,must`

Read `AGENTS.md` first. Owner: Person 3: doctor view.

## Context
Medicine actions come from fixed rules, not from the model or the language model. For each home diabetes drug the code asks four questions in order and the first yes decides: unsafe now (hold); can cause lows and she will need less (reduce); readings staying high with no lows (increase, after admission only); otherwise continue.

## Do
- Create `rules/table.py`: a list of rules, each with `cls`, `action`, `when` (a function of facts and tier), `short_reason`, `search_text` (for `cite`) and `restart_when`.
- Fill it from Diabetes Canada Appendix 7 (kidney function bands: eGFR 45 to 59, 30 to 44, 15 to 29, under 15) and Appendix 8 (sick-day list). Read the actual table cells; do not copy thresholds from memory.
- Cover at least: metformin, SGLT2 inhibitors, sulfonylureas, DPP-4 inhibitors (linagliptin needs no kidney change), basal insulin.
- Write `decide_meds(home_meds, facts, tier)` in `rules/decide.py`. Rule order is the ladder order.
- For `reduce` on insulin, compute `dose_range` from the home dose and `INSULIN_REDUCE_RANGE`, rounded to whole units (16 units gives 8 to 13).
- Hard stop: never return `hold` for basal insulin when `diabetes_type` is 1.
- The `increase` step only runs when facts include post-admission readings; at admission it never fires.

## Contract
Returns a list of medicines in the contract's shape, with `why` set to the rule's `short_reason` and `source` empty. C3 fills those.

## Done when
- [ ] On the Gupta fixture: metformin `hold`, empagliflozin `hold`, insulin glargine `reduce` with range 8 to 13 units, linagliptin `continue`.
- [ ] A type 1 patient with poor kidney function never gets basal insulin `hold`.
- [ ] A well patient with normal kidney function gets `continue` for every drug.
- [ ] Each rule has a comment naming the appendix or chapter it came from.

## Not in scope
Guideline retrieval and wording (C2, C3).

## Depends on
S0.

## Blocks
D2, D4.

---

# [D2] build_plan() and the doctor screen

Labels: `doctor,phase-1,must`

Read `AGENTS.md` first. Owner: Person 3: doctor view.

## Context
This is the screen the challenge is judged on. The mentor's rule: one or two steps, no training, no questions to answer.

## Do
- Write `build_plan(note_text)`: `extract_note`, then `predict`, then `decide_meds`, then `explain` for each medicine; add `testing` (extra checks at `EXTRA_CHECK_TIMES`, capped, when tier is `high`; `protocol_on` true). Return an unsigned plan.
- Step 1: a text box prefilled with Mrs. Gupta's note and one button.
- Step 2, one page, top to bottom: an opening line saying what changed (kidneys worse, eating less, doses unchanged); her risk as a percentage with how many times the ward average; the two or three reasons; her risk with insulin continued and held, labelled as an association; inputs not found in the note.
- Then the medicine table: drug and home dose, action, dose range, the sentence, and the guideline excerpt with its link.
- Then testing: the extra check times and the low-sugar protocol switch.
- The doctor can change any action, pick a dose inside or outside the range, and remove a check. Then one Sign button.
- Show a loading state. If Cohere is slow, the cached Gupta result must appear within two seconds.

## Contract
Reads and writes the plan object only. Build first against `fixtures/gupta_plan.json`, then swap in the real functions.

## Done when
- [ ] From a pasted Gupta note to a signable plan in two clicks, with no typing required.
- [ ] The screen shows a probability, at least two reasons, four medicine rows each with a source or "no guideline support found", and the testing section.
- [ ] No new drug is ever suggested. No dose appears that the code did not compute or the doctor did not type.
- [ ] The risk number appears nowhere outside this screen.

## Not in scope
Nurse and patient views. Events (D4).

## Depends on
S0. Uses M2, C1, C3, D1 as they land.

## Blocks
D3, X1.

---

# [D3] Sign-off, plan store and add_event()

Labels: `doctor,phase-2,must`

Read `AGENTS.md` first. Owner: Person 3: doctor view.

## Context
Signing is what releases the plan to the nurse and patient views. A small shared store lets the three views see the same plans and events during the demo.

## Do
- Write `sign_plan(plan, doctor, choices)`: apply the doctor's edits to `doctor_choice`, set `signed.by` and `signed.at`.
- Add a plan store the three views share (a JSON file or in-memory server state is enough for the demo).
- Write `add_event(plan_id, event)`; events are append-only.
- Load the invented ward patients from X1 into the store at start-up as already-signed plans.

## Contract
Unsigned plans are invisible to `rank_queue` and the patient card.

## Done when
- [ ] After signing Mrs. Gupta's plan, it appears in the store with `signed.at` set.
- [ ] An unsigned plan never appears in the nurse queue.
- [ ] An event added from one view is visible from another without a restart.

## Not in scope
Authentication, real user accounts.

## Depends on
S0, D2.

## Blocks
N1, N2, P1, D4.

---

# [D4] Doctor screen shows overnight events and drafts a change

Labels: `doctor,phase-3,stretch`

Read `AGENTS.md` first. Owner: Person 3: doctor view.

## Context
Phase 3 closes the loop. What the nurse and family record overnight comes back to the doctor as a new draft, never as an automatic change.

## Do
- On the doctor screen, list each patient's events since signing: symptoms, calls, readings, nurse-added checks.
- When a reading of 3.9 or lower arrives, re-run `decide_meds` with the reading in facts and show a new draft marked "Needs your review". Diabetes Canada Chapter 16 says to change therapy after such a reading unless there is an obvious cause.
- When a reading under 5.0 arrives with no low, show "Consider reducing insulin" with the range from config. This threshold is a placeholder from one hospital's protocol; label it so until a mentor confirms.
- A draft changes nothing downstream until the doctor signs it.

## Contract
Reads `events`; produces a new unsigned plan version.

## Done when
- [ ] Adding a reading of 3.6 to Mrs. Gupta produces a visible draft with a medicine review.
- [ ] The nurse queue is unchanged until that draft is signed.
- [ ] The events list shows who recorded each event and when.

## Not in scope
Automatic order changes.

## Depends on
D1, D3. N2 and P1 emit the events.

## Blocks
X1.

---

# [N1] rank_queue(): ranking, cut-off, cap and priorities

Labels: `nurse,phase-2,must`

Read `AGENTS.md` first. Owner: Person 4: nurse, patient, demo.

## Context
The nurse worklist is ranked by risk. Extra checks go only to patients at or above a risk cut-off, with a cap per patient, so a quiet ward is not over-checked and a busy one is not silently under-checked.

## Do
- Write `rank_queue(plans, now, staffing)` in `nurse/queue.py` as a pure function over signed plans.
- Each patient's checks: routine checks, plus the signed `testing.extra_checks` (never more than `MAX_EXTRA_CHECKS_PER_NIGHT`), plus any `nurse_flag` checks.
- Order the list: 1) calls not yet acknowledged; 2) severe symptoms (`confused`, `hard_to_wake`); 3) required checks that are overdue; 4) other symptoms, with that patient's next check brought forward to now; 5) checks due, highest risk first; 6) everyone else, highest risk first.
- Each item carries `tier`, `next_check_at`, `badges` (`new`, `moved_earlier`, `added_by_nurse`, `symptom`, `call`) and `reasons_for_position`. It never carries the probability.
- Capacity: `staffing.nurses` times `SPARE_MINUTES_PER_NURSE`. If extra checks need more minutes than that, set `overbooked` with both numbers. Drop nothing.
- Spare capacity never adds checks. Other patients' checks never change when one patient is added or flagged.

## Contract
Returns `{"items": [...], "overbooked": null or {"needed_minutes", "available_minutes"}}`.

## Done when
- [ ] A call puts that patient first, above everything.
- [ ] A `shaky` symptom moves the patient above all patients with no events and sets their next check to now.
- [ ] Adding a tenth patient changes no existing patient's number of checks.
- [ ] With one nurse and many high-tier patients, `overbooked` is set and every check is still listed.
- [ ] With five nurses and one routine patient, that patient has zero extra checks.
- [ ] No item contains a probability.

## Not in scope
Screens. Timed escalation (N2 stretch).

## Depends on
S0. Uses fixtures until D3 lands.

## Blocks
N2.

---

# [N2] Nurse screen: worklist, add a check, change badges, "On my way"

Labels: `nurse,phase-2,must`

Read `AGENTS.md` first. Owner: Person 4: nurse, patient, demo.

## Context
Nurses see the patient far more than the doctor does. The screen is one list, readable at a glance, with nothing to configure.

## Do
- Show `rank_queue` output as one list: bed and name, tier, next check time, badges, and the short reasons from the signed plan (not the number).
- "Add a check" on any patient writes a `nurse_flag` event. The added check shows "Added by nurse" with the time until someone removes it.
- Every change since the nurse last looked carries a badge until she taps the row.
- A call shows at the top with one button, "On my way", which writes an `ack` event.
- Recording a reading writes a `reading` event. A reading under 4.0 shows the low-sugar protocol steps: 15 g of fast sugar, recheck in 15 minutes, repeat until above 4.0.
- If `overbooked` is set, show a banner with the two numbers and "tell the charge nurse".
- Stretch: if a call has no `ack` after `ESCALATE_AFTER_MINUTES`, show it to every nurse.

## Contract
Reads `rank_queue`; writes events through `add_event`.

## Done when
- [ ] Adding a check by hand is visible on the list with its flag.
- [ ] A patient's call appears at the top within a second or two and clears from the top after "On my way".
- [ ] The screen shows no probability anywhere.
- [ ] Changed rows are visibly different from unchanged rows.

## Not in scope
Staffing configuration screens.

## Depends on
N1, D3.

## Blocks
X1.

---

# [P1] Patient and family card: symptoms, call nurse, status

Labels: `patient,phase-2,must`

Read `AGENTS.md` first. Owner: Person 4: nurse, patient, demo.

## Context
From the mentor: reading is not understanding. Many patients have poor eyesight, pain, low comfort with tablets, or cannot speak; family will often be the one pressing. The hospital already has a call bell, so the value here is what the card sends to the nurse.

## Do
- Show the card only for a signed plan where the patient is on insulin or a sulfonylurea. Risk tier does not decide who gets it.
- No risk number and no risk wording. A short line says how often sugar will be checked tonight, from the signed plan.
- Six symptoms as large picture buttons with one or two words each: shaky, sweaty, heart pounding, very hungry, confused, hard to wake. Tapping one writes a `symptom` event. It does not call the nurse.
- One large "Call my nurse" button writes a `call` event. The screen says "Calling your nurse" until an `ack` event arrives, then "Your nurse is coming".
- A fixed line: if she is hard to wake or cannot swallow, use the call bell or shout for help now.
- A Listen button reads the card aloud using the browser's speech. Touch targets at least 44 px. Works one-handed on a tablet.
- Stretch: the family's language, with wording from Cohere checked by a speaker.

## Contract
Writes `symptom` and `call` events; reads `ack` events and `testing`.

## Done when
- [ ] A patient on metformin only gets no card. A routine-tier patient on insulin gets one.
- [ ] Tapping a symptom changes the nurse queue order without a call appearing.
- [ ] The status text changes only after the nurse taps "On my way".
- [ ] The words "low risk", "slight risk" and any percentage appear nowhere on the card.

## Not in scope
Explaining medicine changes to the patient.

## Depends on
S0, D3.

## Blocks
X1.

---

# [X1] Demo ward, script, cached run and recorded backup

Labels: `demo,must`

Read `AGENTS.md` first. Owner: Person 4: nurse, patient, demo.

## Context
Three minutes on the three users leaves about two for the hook, the model and the impact. Live Cohere calls have been slow, so the demo runs on cached results with a recording as backup.

## Do
- Create `fixtures/ward.json`: five or six invented, signed plans across both tiers, clearly labelled as sample patients. Include one on a sulfonylurea and one on no drug that causes lows.
- Write the click-by-click script in `DEMO.md`, in time order: doctor pastes the note, reads, signs; the nurse list updates; the patient card appears; at 3 a.m. her husband taps a symptom and then calls; the nurse taps "On my way" and records a reading; the doctor sees the draft.
- One person speaks while another clicks. One person explains the model once, on the doctor screen.
- Confirm every Cohere step in the script returns from cache.
- Record the whole run as a video once it works end to end.
- List the mentor questions from AGENTS.md and get answers before the demo.

## Contract
`fixtures/ward.json` follows the plan contract.

## Done when
- [ ] `DEMO.md` exists and a full run fits the time limit when rehearsed with a timer.
- [ ] The run works with the network turned off.
- [ ] The backup recording is saved somewhere all four people can reach.
- [ ] Mentor answers are written into AGENTS.md.

## Not in scope
New features.

## Depends on
D2 for the first rehearsal; N2 and P1 for the full run.

## Blocks
Nothing.

---

# [X2] Pitch slides: hook, model, limits, impact

Labels: `demo,must`

Read `AGENTS.md` first. Owner: Person 1: model and submission.

## Context
The presentation is scored on clinical impact, the prediction task, use of Cohere, and creativity. Say the model's limits before a judge asks.

## Do
- Hook: her kidneys got worse and she is eating less, but her doses did not change.
- Model: prevalence 2.5%, AUROC and calibration from M4, top fifth of scores holds about 40% of lows (update after M1).
- Design choice: main model uses everything in the record by hour 8; bedside model uses 26 inputs from a note, trading about 0.04 AUROC for usability. Name the leak fixes you made.
- What the score is for: it decides who gets extra checks. Medicine suggestions come from guideline rules and her note.
- Cohere: note reading, guideline search with rerank and citations, grounded explanations.
- Impact line: extra checks for one patient in five cover about 40% of lows; say what that costs in checks.
- Limits: one hospital's data, association not cause, thresholds need clinical sign-off.

## Contract
Every number on a slide traces to an issue (M1, M4, M5).

## Done when
- [ ] Slides cover the four rubric criteria.
- [ ] No number on a slide is older than the M1 rerun.
- [ ] A limits slide exists.

## Not in scope
The live demo (X1).

## Depends on
M1, M4. M5 if done.

## Blocks
Nothing.
