# AGENTS.md

Instructions for AI coding assistants working in this repo. Codex reads this file directly, and Claude Code reads it through CLAUDE.md. People should start with README.md.

## How to treat the files here

- DECISIONS.md is the only record of team decisions. Read it before any task. If a task depends on something still open there, do the parts that don't depend on it first. For the rest, propose two or three options with their trade-offs and ask. If the task itself gives an answer, such as a track, follow it for that task and say that DECISIONS.md still lists it as open. Don't assume an answer, and only record a decision when someone says the team agreed it.
- docs/official/ is from the organizers. Treat it as constraints. The .md files there are text copies of the parts relevant to coding. The original wins if they differ: the PDF, or for the GEMINI overview the copy in HDN.
- docs/research/ is background research Grace collected before kickoff. It's evidence and options, not decisions, and the team hasn't discussed it. Don't treat any product direction or example there as chosen, and don't start building one unless DECISIONS.md names it. Findings labelled [Tested] or [Research] are defaults for how to build something, never a choice of what to build. Section 5 says which doc helps with which task.
- Prep code is code written before kickoff to try out a design. So far that's stage1/export_linear_model.py, models/load_linear_model.py, and the Stage 1 modules and notebook in stage1/ (see stage1/README.md). It's inspiration, not a design. Each prep file must say so in its header, list the assumptions it rests on, and say how it was tested. Prep code is tested only on made-up data. After kickoff, those assumptions get checked against the challenge documents, the organizers' answers, or aggregate-only checks in HDN, which shows how much of the code still applies. Until then, treat each assumption as unchecked, and say which ones your task relies on. Draw on prep code where it fits, but don't treat its structure, interfaces, or unlabelled defaults as the plan. A check in it that enforces a rule keeps that rule's weight, such as check_parameters_only() in the exporter, which keeps training rows out of the export (rule 2).
- Examples anywhere in this repo are illustrative only. Don't infer a preference from which example was chosen.
- Most facts below were checked on Dec 9, before kickoff. The diabetes challenge lines come from the statement the team got on Dec 10. The challenge briefing (Thursday 3:30 PM) and the first look at the data in HDN may change them. If a newer organizer source, such as a new file in docs/official/ or an organizer email, differs from a line here, follow the newer source and point out the difference.

Labels say how strongly each piece of guidance should steer the work. Grace created them before the team met. They're her convention, not a team decision, and the team can change them.

| Label | Source | How to treat it |
|---|---|---|
| [Rubric], [Handbook], [Call], [Docs] | The organizers' rubric, the handbook, what organizers said on the orientation call, or other official documentation: the event page, the diabetes challenge statement, the organizers' data documentation, and Cohere's docs and SDK | A constraint or fact |
| [Tested] | Checks we ran ourselves, such as the Dec 9 coding tests in docs/research/cohere-api-tests.md and Grace's check of HDN's package versions | A strong default for how to build something, never for what to build. Say why when departing from it |
| [Research] | Published evidence in docs/research/, where a doc labels it [Research], [Research: strong], or [Research: moderate] | A strong default for how to build something, never for what to build. Say why when departing from it |
| [Option] | Anything else, including guesses and examples | Open. Propose options and ask |

- Labels don't settle anything DECISIONS.md lists as open. When a task touches an open item, such as the retrieval approach, the units policy, or which model handles which step, use the labelled guidance to describe each option and its trade-offs neutrally, then ask.
- The rubric is the scoring sheet. The orientation call and the handbook's evaluation focus came before it, so where they seem to differ from it, follow the rubric. What judges reward informs the open choices, but doesn't make them.
- The rubric and the diabetes challenge statement don't conflict, but they differ in places (section 1). Neither overrides the other. Criterion 3 is "Use of Cohere" in the rubric and "advanced features and functionalities of the AI system" in the challenge. Unlike the rubric, the challenge names calibration and bases three scores on the presentation. Satisfy the challenge and aim for the top score on each rubric criterion.
- Facts about the data from the GEMINI data overview or the public GIM documentation are marked "pending HDN check" until someone confirms them in HDN. The GIM site describes a 2023 public release that may differ from the hackathon files. Build these facts in as defaults behind a named setting, not as rules.
- Unlabelled text in docs/research/ is background. Use it as evidence when describing options, not as a default. Other unlabelled lines describe this repo or how to work in it.

## 1. Event

- [Handbook] Dec 10 to 11, 2026, at Cohere's Toronto office. Teams of four.
- [Docs] The challenges ([event page](docs/official/event-page.md)):
  - Diabetes: "Design an AI system that uses patient history, laboratory tests, and medications data and automates the prescription of medications to optimize blood sugar control in the hospital." The diabetes challenge PDF has the same sentence in a box on page 1, ending "in hospital". The box is an image in the PDF, and the repo's text copy includes it, transcribed from the image. The challenge's detailed instructions (below) focus the task on avoiding hypoglycemia.
  - Heart attack: "Design an AI system that identifies early warning signals of heart attacks based on patient data and facilitates early investigation and treatment."
- [Handbook] Stage 1: a lightweight binary ML model trained inside Health Data Nexus (HDN), a cloud JupyterLab the data can't leave. The trained model artifact and its feature schema are exported from HDN.
- [Handbook] Stage 2: an app on our laptops that uses Cohere's API together with the exported model. The organizers provide standardized synthetic admission notes for testing and demos.
- [Docs] Hacking time is Thursday 4:00 to 7:30 PM (dinner at 6:00) and Friday 8:45 AM to 1:00 PM (lunch at noon). The diabetes test labels and the evaluation script arrive at 8:45 AM Friday. Final submissions and pitch prep start at 1:00 PM Friday, demos at 2:00 PM, and judging at 3:15 PM. All times are approximate.
- [Rubric] The judging rubric ([docs/official/judging-rubric.md](docs/official/judging-rubric.md)) has four criteria. Each is scored 1 to 5, and the scores add up to a total out of 20, so each criterion counts equally. There's no separate presentation score.
  - Clinical impact: the potential to improve patient outcomes, reduce complications, save clinician time, or improve resource use. A 1 is a "vague solution or unclear beneficiary", a 3 a "clear problem; moderately impactful solution", and a 5 "clear value to a pressing problem".
  - Prediction task: the quality of the ML solution, scored against the organizers' benchmark. A 1 is "major flaws (e.g., data leakage) or far below benchmark", a 2 "below benchmark", a 3 "matches benchmark", a 4 "exceeds benchmark", and a 5 "substantially exceeds benchmark; sound technical approach".
  - Use of Cohere: "smart use of Cohere capabilities". A 1 is a "basic chat interface with shaky outputs", a 3 "multiple features, some tool use", and a 5 a "cohesive multi-feature design; useful agentic processes".
  - Creativity, originality, and ambition: "fresh framing, non-obvious combination of features, and the scope of the challenge undertaken". A 1 is a "conventional approach; minimal challenge or effort", a 3 "some clever ideas; moderate challenges and iteration", and a 5 a "distinctive, ambitious approach; clear persistence and growth".
- [Handbook] The handbook's evaluation focus (section 6.1) came before the rubric and differs from it in places. It names "calibration pitfalls" next to leakage for the prediction task, and lists "tool use, grounded retrieval/citations, structured outputs, agentic workflows" as good use of Cohere. Its creativity theme had "thoughtful clinical UX", which the rubric's creativity criterion doesn't mention.
- [Call] On the Dec 7 orientation call, before the rubric came out, Prof Sen said judging is "kind of in two parts". One is the modelling: does it make sense, and are there "cool predictors" beyond the ones the organizers recommend. The other is the "AI dashboard, which is kind of the main thing", where judges look for the story. [Option] "AI dashboard" seems to mean the whole Stage 2 app, not a particular interface. [Call] If the app isn't useful "from the perspective of a physician or patient ... in terms of mitigating health risks, then you haven't done the challenge." Amol Verma later said in passing, while January was urging everyone to sleep, that teams are judged on the presentation "more than anything".

Diabetes challenge [Docs] ([docs/official/diabetes-challenge.md](docs/official/diabetes-challenge.md), from Dec 10). Quotes are verbatim:
- Purpose: an AI system that helps guide a patient's diabetes treatments when they're admitted to hospital. It "should focus on avoiding the severe complication of hypoglycemia (low blood sugar), which can result from over-treatment of diabetes." The system "will be used at the time a patient gets admitted to hospital and it can provide advice directly to patients, doctors, or both." It may focus on risk, risk factors, treatment recommendations, "or another clinically useful task".
- Step 1 is a model that predicts the probability of hypoglycemia as a binary outcome, built in HDN on the GIM dataset (v1.0.1). Step 2 is an AI system powered by Cohere's technology and built around that model. It advises patients, physicians, or both "through a user interface". It "should allow patients and/or physicians to interact with the prediction tool, and ideally would have an intuitive user-friendly interface".
- Cohort: the organizers' pre-processing script keeps patients "receiving at least one antidiabetic medication (AHFS code starting with 68:20) or having a diabetes ICD-10 diagnosis (E10, E11, E13, or E14)", in every split.
- Label: the same script derives it "as 1 for the entire encounter if raw serum blood glucose has at least one value strictly below 4.0 mmol/L within the first 72 hours after admission (hours 0 to 72), and 0 otherwise." Which glucose variable it uses, and the window's exact edges, are pending HDN check.
- Predictors: the challenge recommends starting with the Encounters, Demographic Variables, Baseline Values, and Medication Administration tables. From Medication Administration, "include only medications administered in the first 8-hour time window to avoid temporal confounding in this static prediction model." Diabetes medication types can be predictors, and "You may explore other predictors if you have time."
- The model is exported from HDN to laptops for Step 2, and it "should be light-weight enough to run on your laptop". "You will not be able to export any data from the Health Data Nexus environment."
- Train and validation data can be used "however you wish". "Do not use the held-out test set until you are ready to evaluate your final model."
- Test set: at 8:45 AM Friday, teams get the test labels, "a two-column .csv named 'encounter_num, label'", and an evaluation script. Teams then save probabilities "for every encounter_num in the test data" as "a two-column .csv named 'encounter_num, predicted_probability'". They run the script and submit its PNG to the Google Drive folder the challenge links. The PNG's file name has every member's last name and "diabetes", as in JonesKrishnanWenRoberts_diabetes.PNG. How the PNG leaves HDN, and when it's due, are pending organizers.
- Scoring: each team assesses its model on the held-out test set "with a focus on both calibration and discrimination". No benchmark is given (pending organizers). A mentor said on Dec 10 that Cohere's baseline AUC for the diabetes task is 0.65 (pending organizers). Teams may also present "measures of model performance or explainability".
- Criteria, in the challenge's order: "prediction model performance", "clinical impact of the AI system", "advanced features and functionalities of the AI system", and "creativity, originality, and ambition". Each team gives a clinical presentation and demo, and "This presentation is the basis for the clinical impact, advanced features, and creativity scores."
- Demo case: Mrs. Gupta's admission note, in the challenge. Teams "generate a predicted probability for Mrs. Gupta" and show how she or her physicians would use the tool. Then they show how it "supports better-informed decisions about next steps in testing and treatment." Her note lists home medications, while the recommended medication predictors are what's given in the first 8 hours, so her medication inputs are pending organizers.
- Guidelines: the system "may, if useful, incorporate additional information". The challenge's examples are four Diabetes Canada chapters: 14 (Hypoglycemia in Adults, 2023 update), 16 (In-Hospital Management of Diabetes), 12 (Glycemic Management in Adults With Type 1 Diabetes), and 13 (Pharmacologic Glycemic Management of Type 2 Diabetes in Adults, 2024 update).

Quirks in the challenge [Docs]. Each applies only if the team's design has the part it names. None of them says what to build:
- The challenge's table lists every insulin under one code, 68:20.08. If the team's features use AHFS codes alone, they can't tell insulin types apart. Whether the data names each drug is pending HDN check.
- The table lists gliclazide under "68:20." with alfacalcidol, a vitamin D analogue, and the other sulfonylureas under 68:20.20. If the team's features group drugs by code, a 68:20.20 flag misses gliclazide, and a "68:20." flag mixes it with alfacalcidol (pending HDN check of drug names). Matching "68:20." as a prefix would also catch every other 68:20 code. The cohort rule's "starting with 68:20" covers "68:20." too, so the cohort may include patients who got only alfacalcidol (pending organizers).
- Mrs. Gupta's note gives her hemoglobin A1c as 0.067, a fraction (6.7%). If the team's features include A1c, the note's value and the data's values have to be in the same unit. The data's unit is pending HDN check.
- The label counts lows from hour 0, and the recommended medication window is the first 8 hours, so the two overlap. If the team's medication features include rescue drugs for a low, such as dextrose or glucagon, a dose given for an early low would leak the label. Which rescue drugs appear in the first 8 hours is pending HDN check.

## 2. Rules

1. [Handbook], [Call] Never export, copy, download, print, or screenshot rows, tables, or notes from either HDN dataset.
2. [Handbook], [Call] Only these may leave HDN: the trained model artifact and its feature schema, summary results such as metrics, calibration tables, or feature importances, and package version numbers. On the call, January Adams (T-CAIREM, which runs HDN) said putting "aggregate or derived outputs" into coding assistants is "okay". Nothing that describes individual patients or very small groups may leave. No minimum group size has been set yet, so code that prints counts or metrics by group makes the minimum a setting with no default. The diabetes predictions CSV and test label file describe individual encounters, so rules 1 and 3 apply to them. [Docs] The diabetes challenge also has teams submit the evaluation script's PNG to a Google Drive folder (section 1). How it leaves HDN is pending organizers.
3. [Handbook], [Call] Never put data from either HDN dataset into Cohere's API or any AI tool, Claude Code and Codex included. That covers the real, de-identified diabetes (GIM) data and the synthetic heart-attack data, including its free-text complaint notes. The organizers' standardized synthetic demo notes are separate and are meant for Stage 2. If HDN data shows up in a session, don't use or repeat it. Say so and continue with invented examples.
4. [Call] No attempt to identify anyone, and no linking the data with other datasets. These are HDN's event terms, which January Adams went through on the call.
5. [Handbook] No calls to external LLM APIs from inside HDN.
6. Use HDN only during the scheduled hacking hours, unless the organizers make a new statement allowing other times. Grace set this rule because the call was mixed. [Call] On the call, Prof Sen first said there's no night hacking and later that it's "really up to you", and the organizers noted that HDN logs who is in and when. Before Thursday, they asked for no data analysis at all.
7. [Handbook] Test and demo Stage 2 only on the organizers' synthetic notes or on fictional text.
8. [Handbook] Each person uses their own event key from the `CO_API_KEY` environment variable. Never hardcode, print, log, or commit a key, and don't read .env files. When Claude Code starts in the repo root, its project settings block .env, every .env.* file (including .env.example), and .envrc.
9. [Call] Stage 1 outputs should be in Python. The organizers expect the validation scripts to be Python.
10. Never push to this repo from HDN. Stage 1 code is written here and copied in. This one isn't from the organizers. It follows from rules 1 and 2.

## 3. Repo layout

- README.md: setup and rules for people.
- DECISIONS.md: team decisions, and what's still open.
- docs/official/: organizer material as text copies, with PDFs for the handbook, the event page, and the rubric. The diabetes challenge's PDF and the GEMINI data overview's source aren't in the repo.
- docs/research/: background research, not decisions (section 5).
- docs/code-inspiration.md: links to official Cohere examples, and gotchas.
- stage1/: Stage 1 code to copy into HDN, including export_linear_model.py (see stage1/README.md).
- models/: the exported model and its feature schema, and load_linear_model.py, which scores with them (see models/README.md).
- data/demo-notes/: the organizers' synthetic demo notes, the only data files git tracks.
- scripts/smoke_test.py: checks a key against the chat, fast chat, embed, rerank, and translation models (not Parse or Transcribe).
- app/: the Stage 2 app. Code that doesn't depend on an open decision, such as shared helpers for calling Cohere, can start here before the team picks a framework.

## 4. Cohere

Models [Handbook] (handbook 5.1):

| Capability | Model ID | Notes |
|---|---|---|
| Agentic chat | `command-a-plus-05-2026` | Reasoning, extraction, tool calling, structured JSON, citations |
| Fast chat | `north-internal-experimental` | Hackathon-only. Returns thinking blocks before the text |
| Embeddings | `embed-v5.0-pro` | `input_type="search_document"` for documents, `"search_query"` for queries |
| Rerank | `rerank-v5.0-pro` | |
| Document parsing | `parse-v5.0` | `co.parse`. [Docs] One page image per call (see below) |
| Translation | `north-small-translate-1.0` | Hackathon version, called through `co.chat` |
| Transcription | `cohere-transcribe-03-2026` | `co.audio.transcriptions.create(...)`. [Docs] It needs a language |

Environment variables (as in .env.example, which Claude Code can't read): `CO_API_KEY`, `COHERE_CHAT_MODEL`, `COHERE_EMBED_MODEL`, `COHERE_RERANK_MODEL`, `COHERE_PARSE_MODEL`, `COHERE_TRANSLATE_MODEL`, `COHERE_TRANSCRIBE_MODEL`, and `EXPORTED_MODEL_PATH`.

[Handbook] The handbook says the two North models are experimental and made available only for this event, so follow the handbook for them. For everything else, Cohere's public docs apply. The handbook's text is in [docs/official/cohere-technical-handbook.md](docs/official/cohere-technical-handbook.md).

Handbook patterns [Handbook]:
- Call `cohere.ClientV2` directly, not langchain-cohere.
- Keep the numerical prediction in the Stage 1 model. The LLM extracts validated inputs from the note, calls the model as a tool, and grounds advice in Canadian guidelines. The handbook encourages going beyond this baseline. It also says "How you design the agent loop, retrieval pipeline, and UI is completely up to your team", so this flow is a baseline, not a requirement.
- For answers, keep only content blocks with `type == "text"`. Thinking text is in blocks with `type == "thinking"` (`c.thinking`). [Tested] Both chat models returned thinking blocks in every Dec 9 call, so this applies to both.
- Tool loops: cap the rounds, leave tools out of the final round to force an answer, and append `res.message.model_dump(exclude_none=True)` to the history.
- Structured output: `response_format={"type": "json_object", "json_schema": Model.model_json_schema()}`, then validate with Pydantic.
- Citations: pass `documents=[{"id": ..., "data": {"source": ..., "text": ...}}]` to `co.chat` and read `res.message.citations`.
- Embed with `embedding_types=["float"]` and read `.embeddings.float_`. In `co.rerank(...).results`, each `index` points back into your input list.
- Embed and rerank limits are shared by every team at the event. If the app embeds guideline chunks, index them once and reuse the stored embeddings. Avoid tight parallel loops, and retry HTTP 429 (`TooManyRequestsError`) with exponential backoff. [Docs] The diabetes challenge links four Diabetes Canada chapters (section 1).

Limits the handbook doesn't mention [Docs] (checked in cohere 7.3.2 and Cohere's v2 API reference on Dec 9):
- `response_format` can't be combined with `documents=` or `tools=` in one call, so a step that needs both has to be split into separate calls.
- `strict_tools=True` makes tool calls follow the tool schema. Cohere marks it experimental, and each tool needs at least one required parameter.
- Schemas sent with `response_format`, and tool schemas sent with `strict_tools=True` (including the handbook's PatientFeatures), have limits. The top level must be an object, and every object needs at least one required field. `minimum`/`maximum`, length limits, and `allOf`/`oneOf`/`not` aren't supported, but Pydantic emits `minimum`/`maximum` for `Field(ge=..., le=...)`. Remove those from the schema you send and keep the range checks in Pydantic. In these modes, make fields that may be missing required but nullable (`x: float | None` with no default). With `response_format`, ask for JSON in the prompt.
- Cohere's docs don't list the North models for structured outputs. Test `response_format` and `strict_tools` on `north-internal-experimental` before relying on them.
- `co.parse` takes one page image per call (`document={"type": "image_url", "image_url": <data URI or URL>}`), not a PDF. Render pages to images first, or use pypdf.
- `co.embed` takes at most 96 texts per call.
- `ClientV2` silently retries 429, 408, 409, and 5xx errors twice and times out after 300 s by default. Pass `timeout=`, and `max_retries=0` when you retry yourself or measure latency, so a call can't hang for 5 minutes. A 429 whose body isn't JSON arrives as a plain `ApiError` with `status_code == 429`, not as `TooManyRequestsError`.
- Citations have a `type` (`TEXT_CONTENT`, `THINKING_CONTENT`, or `PLAN`) and a `content_index`. If the app shows citations, only `TEXT_CONTENT` ones point into the answer text.
- Cohere's docs say the first few requests with a new schema or tool set are slower. [Tested] The Dec 9 tests saw no such delay for two new schemas and one new strict tool (one sequence each). If the demo calls the API live, one call per schema and tool set at startup still checks that the API accepts them.
- `tool_choice="REQUIRED"` forces a tool call and `"NONE"` forces a direct answer. It's documented for Command R7B and newer, so test it on the hackathon models.
- Older examples that use `cohere.Client` (v1) need translating to `ClientV2`. Cohere's structured outputs page shows a `"schema"` key, but v2 and the handbook use `"json_schema"`, and the SDK passes a wrong key through without an error.

Tested behaviour [Tested] (Dec 9, details in [docs/research/cohere-api-tests.md](docs/research/cohere-api-tests.md)). Each line says what the tests saw and what it means if the app uses that feature. None of it says what to build:
- Command A+ rejects `thinking={"type": "disabled"}` (HTTP 400). `north-internal-experimental` accepts it, but its reasoning then spills into the visible answer (up to 4,208 words, sometimes repeating itself).
- One HTTP 422 `NO_VALID_RESPONSE_GENERATED` and one HTTP 500 came up in testing. Retrying once, then falling back or showing an error, is one way to handle them.
- If the app uses the LLM to extract values from notes: extraction kept units as written and didn't invent missing values, but field placement and wording varied between runs, so values need normalizing and validating in code. An exact quote for every extracted item, checked in code against the note while ignoring case and spacing, never failed (174 quotes). The model kept a value the note had corrected later, unmarked, in 13 of 13 runs, and in the one run of a troponin note it turned "<0.01" into 0.01. A `corrected_later` flag and a `value_as_written` field, with a prompt rule written for exactly these cases, fixed both in a small test (3 of 3 and 2 of 2 runs).
- If extraction uses Command A+: at temperature 0, 4 of 8 runs looped in their thinking for about 3 minutes, and some returned non-JSON despite `response_format`. At the default temperature, 1 of 20 calls also looped. Checking that `finish_reason` is COMPLETE, and validating with Pydantic, catches the loops that end without valid JSON.
- A rich extraction from a messy note took 12 to 31 s when its thinking didn't loop, and about 3 minutes when it did. Its per-request timeout (`request_options={"timeout": ...}`) has to allow for that whether or not someone waits. If someone does, showing progress is one option.
- If the app parses PDFs with `co.parse`: it took 12 to 27 s per page and writes image descriptions into its markdown. Parsing once and caching avoids paying that again. Stripping images, running headers, and the reference list before chunking kept them out of search results. pypdf glued words together on a two-column journal PDF.
- If the app grounds answers in a guideline: in one test (4 questions, one run each), search was at least as accurate as sending the whole chapter, about twice as fast, and cited the right passages. The search embedded the query, took the cosine top 8, and reranked to the top 3. In the practice run, though, it dropped the passage that answered one question most directly, so retrieval needs testing on a few questions with known answers. Citations can be missing, or attached to chunks that don't contain the cited facts, so they need checking. Rerank scores weren't comparable across questions, so a fixed cut-off didn't separate relevant chunks from the rest.
- Asked plainly, the model never refused clinical requests and added no review note. With guideline excerpts it got the core rule right but added details the excerpts don't contain, and contradicted one. So if the app gives clinical advice from retrieved excerpts, handling empty retrieval in code avoids relying on the model to decline, and declining is one option. If the app computes doses or other arithmetic, doing it in code avoids the model's variable answers. If the app shows a clinician-review notice, the app has to add it, since the model added none when asked plainly. The `NO_GUIDELINE_SUPPORT` system line from the tests doc can back up a code check, but it was tried only once per case and never with irrelevant excerpts, so it needs testing before anyone relies on it. `safety_mode` changed nothing visible.
- `thinking={"type": "enabled", "token_budget": N}` is an exact cap on thinking, and N must be at least 1. On one short extraction (2 runs), N=64 kept every field right in a third of the time. On one multi-step date question, caps of 256 and 64 were wrong in all 4 runs, and even uncapped Command A+ was right only 1 of 2, so code is the safer place for that kind of reasoning. N=1 backfired in its one run: the reasoning moved into the visible answer (2,565 words, 17.9 s).
- If the app streams answers: thinking deltas carry `text=None`, so text has to come only from blocks whose content-start type is "text". Cohere's tool-use citation streaming sample would raise TypeError here. In the one stream tested, each of its 3 citations arrived right after its span had streamed.
- `httpx.TimeoutException` arrives separately from `ApiError`, so code that catches only `ApiError` misses timeouts. One clinical request hit the 60 s client timeout, and an early draft of the messy-notes test lost 9 of its 23 calls to it.

Research-backed patterns [Research] (sources in [docs/research/agent-design-evidence.md](docs/research/agent-design-evidence.md)). Most of this evidence comes from benchmarks and simulations, not patient outcomes. Most of it used GPT-4-era models, and little used Cohere's. Each applies only if the app has the step it names. None of them says what to build:
- If the app computes a score, dose, or unit conversion, the evidence favours doing the arithmetic in code. If a model extracts the inputs, it can call the tool, or code can run the tool on the extracted values. If the app shows the result, showing the inputs beside it lets someone check them. In one 2026 preprint, 80 of a tool pipeline's 146 remaining errors came from extracting the inputs, and the other 66 from bugs in tools an LLM had written.
- If the app cites guidance, retrieval helped modestly across 20 studies, with signs of small-study bias. In another study, 50 to 90% of cited answers weren't fully supported by their sources. So each citation needs checking: that it supports its claim, and that it's about the same drug or condition.
- If the app maps codes or categories, generating them was unreliable: GPT-4 matched only 33.9% of diagnosis codes exactly. Lookup tables or fixed lists avoid that.
- If the app escalates or flags cases for review, rules in code are a sounder trigger than the model's stated confidence, which differed little between right and wrong answers (76.1% against 74.4% on average). Which rules to use is open [Option], for example a missing input that could change the result, empty retrieval, a broken rule, or a Stage 1 risk near the threshold.
- If the app asks the user for missing information, leaving the choice of when to ask to the model alone underperformed. Given the option, models asked no questions in most cases, and the best asking strategy recovered only part of the lost accuracy.
- If the app checks its own outputs, asking the model to critique itself made GPT-4 worse at maths in one study, so checks with code, rules, or sources are the alternative. This evidence comes from reasoning benchmarks, not clinical tasks.
- If the app has multi-step or agentic steps, running each test case several times, and checking the actions taken as well as the final text, catches failures a single run hides. In benchmarks, agents that passed once often failed on repeats.
- If the app flags cases for clinicians, a system that learned when to defer the model's call to them cut false positives by 25% and clinician workload by 66%, with no more missed cancers. That comes from one retrospective simulation of UK breast screening, by the system's developers. It trains on a clinician's read and the true outcome for every case, so it fits only if the data has both (pending HDN check).

Options with weaker or mixed evidence [Option]: converting guideline tables to text before indexing them or putting them in the prompt, a second-model verifier audited in turn, putting reasoning before answer fields in schemas, and answering "why" and "what if" questions by running the Stage 1 model.

Stage 1 export (handbook 4.2 and 5.2, Mario from Cohere on the call, and the Dec 9 checks):
- [Handbook], [Call] The handbook prefers a compact JSON artifact (or XGBoost JSON or ONNX) over pickle or joblib, and Mario recommended copy-pasting a JSON payload out of HDN. JSON avoids Python and scikit-learn version mismatches and is easy to check for patient data. The format is still a team decision.
- stage1/export_linear_model.py and models/load_linear_model.py are prep code for one JSON route, for logistic regression or a linear probability model. They're inspiration, not a default or a model decision, and their headers list the assumptions they rest on. The exporter hasn't run in HDN itself yet. Running it there once early checks those assumptions without choosing the model.
- [Tested] With fake data on Dec 9, using a laptop copy of HDN's package versions, the laptop's probabilities matched scikit-learn's to about 1e-16. If the model is scikit-learn 1.4's LogisticRegression, keeping the default multi_class matters, since multinomial on a binary outcome doubles the log-odds. An unpenalized one needs `penalty=None`, since "none" raises an error. Whatever the model, a wrong unit gave a confident wrong answer with no error, so values need converting to the model's units before scoring.
- [Handbook] joblib is allowed, since the handbook's sample loader uses it, but the handbook's FAQ lists it as a cause of load failures and odd probabilities. It also needs file download from HDN. [Tested] The laptops would have to match HDN's numpy 1.25.2 and scikit-learn 1.4.0, and the repo's environment has numpy 2.x.
- [Tested] HDN's research environment on Dec 9: Python 3.10.13 (conda-forge), numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, and statsmodels 0.14.1. xgboost wasn't installed. [Call] Packages can be installed with pip from HDN's terminal, and adding one, such as xgboost, is a team choice (section 6). Stage 1 code must run on these versions plus any package the team adds, so use Python 3.10 syntax and no scikit-learn 1.5 features such as TunedThresholdClassifierCV.
- Models that store training rows (k-nearest neighbours, SVM support vectors, a vocabulary learned from the notes) would carry patient data out. Don't export those. This follows from rule 2.
- [Handbook] Train on raw SI units, or export the exact scaler and unit conventions, so values from notes pass in directly.
- [Handbook] Avoid `class_weight="balanced"` if probabilities are shown, because it inflates them. Train unweighted (or calibrate) and tune the threshold instead.
- A linear probability model can predict outside 0 to 1, so don't show its raw output as a probability. [Option] Clip it, as models/load_linear_model.py does, or calibrate it.

## 5. Background research, by task

These are all in docs/research/, and all are background, not decisions.

- Choosing a track or product direction: track-comparison.md, then direction-evidence.md.
- Designing the interface: clinical-ui-ux-evidence.md.
- [Research] Choosing which model does which step: cohere-model-benchmarks.md. It found Command A+ strong on an independent tool-use benchmark but near the bottom of two independent clinical benchmarks. If Command A+ handles a clinical step such as extraction, testing it early on the synthetic notes shows how it does.
- [Docs] Cohere Transcribe supports 14 languages, none of them Indian, and doesn't label speakers (sources in cohere-model-benchmarks.md).
- Clinical background, features, and guidelines: diabetes-brief.md or heart-attack-brief.md.
- Canada-India framing: canada-india-context-brief.md.
- Building and checking the Stage 1 model: stage1-methods-evidence.md, and stage1-prep-findings.md for what testing the prep code on fake data found.
- Making the app's AI steps reliable, for whichever steps it has: agent-design-evidence.md.
- Claims about clinician time or resource use: direction-evidence.md section 10.
- The pitch and the demo: pitch-playbook.md.

## 6. Working style

- The team directs the work. Explain trade-offs briefly when there's a real choice, and ask before adding a dependency or a framework.
- Keep modules small and readable.
- Use Python 3.10 or newer, and write scripts in Python instead of shell so they run on any laptop.
- [Rubric] Check for leakage before reporting any Stage 1 score, and report scores against the organizers' benchmark.
- [Rubric] The creativity criterion mentions "iteration" at a 3 and "clear persistence and growth" at a 5. [Option] One way to show them is a short build log of experiments, results, failures, and changes, which the pitch can draw on.
