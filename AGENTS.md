# AGENTS.md

Instructions for AI coding assistants working in this repo. Codex reads this file directly, and Claude Code reads it through CLAUDE.md. People should start with README.md.

## How to treat the files here

- DECISIONS.md is the only record of team decisions. Read it before any task. If a task depends on something still open there, propose two or three options with their trade-offs and ask. Don't assume an answer, and only record a decision when someone says the team agreed it.
- docs/official/ is from the organizers. Treat it as constraints. The .md files there are text copies of the parts relevant to coding, and the PDF wins if they differ.
- docs/research/ is background research Grace collected before kickoff. It's evidence and options, not decisions, and the team hasn't discussed it. Don't treat any direction, example, or recommendation there as chosen, and don't start building one unless DECISIONS.md names it. Section 5 says which doc helps with which task.
- Examples anywhere in this repo are illustrative only. Don't infer a preference from which example was chosen.
- The facts below were checked on Dec 9, before kickoff. The challenge briefing (Thursday 3:30 PM) and the rubric may change them.

## 1. Event

- Dec 10 to 11, 2026, at Cohere's Toronto office. Teams of four.
- The challenges ([event page](docs/official/event-page.md)):
  - Diabetes: "Design an AI system that uses patient history, laboratory tests, and medications data and automates the prescription of medications to optimize blood sugar control in the hospital."
  - Heart attack: "Design an AI system that identifies early warning signals of heart attacks based on patient data and facilitates early investigation and treatment."
- Stage 1: a lightweight binary ML model trained inside Health Data Nexus (HDN), a cloud JupyterLab the data can't leave. The trained model artifact and its feature schema are exported from HDN.
- Stage 2: an app on our laptops that uses Cohere's API together with the exported model. The organizers provide standardized synthetic admission notes for testing and demos.
- Hacking time is Thursday 4:00 to 7:30 PM (dinner at 6:00) and Friday 8:45 AM to 1:00 PM (lunch at noon). Final submissions and pitch prep start at 1:00 PM Friday, demos at 2:00 PM, and judging at 3:15 PM. All times are approximate.
- Judging themes (handbook 6.1):
  - clinical impact
  - prediction task quality: soundness, performance against the track benchmark, and no leakage or calibration pitfalls
  - use of Cohere capabilities (tool use, grounded retrieval and citations, structured outputs, agentic workflows) beyond a basic chat wrapper
  - creativity, originality, and ambition
- The exact rubric: the handbook says it comes at kickoff, and Kari said on the call that she'd post the judging criteria on the event page once they're approved. They weren't there on Dec 9.
- On the orientation call, Prof Sen said judging is "kind of in two parts". One is the modelling: does it make sense, and are there "cool predictors" beyond the ones the organizers recommend. The other is the "AI dashboard, which is kind of the main thing", where judges look for the story. "AI dashboard" seems to mean the whole Stage 2 app, not a particular interface. If the app isn't useful "from the perspective of a physician or patient ... in terms of mitigating health risks, then you haven't done the challenge." Amol Verma later said teams are judged on the presentation "more than anything".

## 2. Rules

1. Never export, copy, download, print, or screenshot rows, tables, or notes from either HDN dataset.
2. Only these may leave HDN: the trained model artifact and its feature schema, summary results such as metrics, calibration tables, or feature importances, and package version numbers. On the call, January Adams (T-CAIREM, which runs HDN) said putting "aggregate or derived outputs" into coding assistants is "okay". Nothing that describes individual patients or very small groups may leave. Test-set scoring and prediction submission instructions come with the challenge prompt.
3. Never put data from either HDN dataset into Cohere's API or any AI tool, Claude Code and Codex included. That covers the real, de-identified diabetes (GIM) data and the synthetic heart-attack data, including its free-text complaint notes. The organizers' standardized synthetic demo notes are separate and are meant for Stage 2. If HDN data shows up in a session, don't use or repeat it. Say so and continue with invented examples.
4. No attempt to identify anyone, and no linking the data with other datasets (HDN event terms).
5. No calls to external LLM APIs from inside HDN.
6. Use HDN only during the scheduled hacking hours. On the call, Prof Sen first said there's no night hacking and later that it's "really up to you", and the organizers noted that HDN logs who is in and when. Before Thursday, they asked for no data analysis at all.
7. Test and demo Stage 2 only on the organizers' synthetic notes or on fictional text.
8. Each person uses their own event key from the `CO_API_KEY` environment variable. Never hardcode, print, log, or commit a key, and don't read .env files. When Claude Code starts in the repo root, its project settings block .env, every .env.* file (including .env.example), and .envrc.
9. Stage 1 outputs should be in Python. The organizers expect the validation scripts to be Python.
10. Never push to this repo from HDN. Stage 1 code is written here and copied in.

## 3. Repo layout

- README.md: setup and rules for people.
- DECISIONS.md: team decisions, and what's still open.
- docs/official/: organizer material, each as a PDF plus a text copy.
- docs/research/: background research, not decisions (section 5).
- docs/code-inspiration.md: links to official Cohere examples, and gotchas.
- stage1/: Stage 1 code to copy into HDN, including export_linear_model.py (see stage1/README.md).
- models/: the exported model and its feature schema, and load_linear_model.py, which scores with them (see models/README.md).
- data/demo-notes/: the organizers' synthetic demo notes, the only data files git tracks.
- scripts/smoke_test.py: checks a key against the chat, fast chat, embed, rerank, and translation models (not Parse or Transcribe).
- app/: the Stage 2 app, created once the team picks a framework.

## 4. Cohere

Models (handbook 5.1):

| Capability | Model ID | Notes |
|---|---|---|
| Agentic chat | `command-a-plus-05-2026` | Reasoning, extraction, tool calling, structured JSON, citations |
| Fast chat | `north-internal-experimental` | Hackathon-only. Returns thinking blocks before the text |
| Embeddings | `embed-v5.0-pro` | `input_type="search_document"` for documents, `"search_query"` for queries |
| Rerank | `rerank-v5.0-pro` | |
| Document parsing | `parse-v5.0` | `co.parse`, one page image per call (see below) |
| Translation | `north-small-translate-1.0` | Hackathon version, called through `co.chat` |
| Transcription | `cohere-transcribe-03-2026` | `co.audio.transcriptions.create(...)`, which needs a language |

Environment variables (as in .env.example, which Claude Code can't read): `CO_API_KEY`, `COHERE_CHAT_MODEL`, `COHERE_EMBED_MODEL`, `COHERE_RERANK_MODEL`, `COHERE_PARSE_MODEL`, `COHERE_TRANSLATE_MODEL`, `COHERE_TRANSCRIBE_MODEL`, and `EXPORTED_MODEL_PATH`.

The handbook says the two North models are experimental and made available only for this event, so follow the handbook for them. For everything else, Cohere's public docs apply. The handbook's text is in [docs/official/cohere-technical-handbook.md](docs/official/cohere-technical-handbook.md).

Handbook patterns:
- Call `cohere.ClientV2` directly, not langchain-cohere.
- Keep the numerical prediction in the Stage 1 model. The LLM extracts validated inputs from the note, calls the model as a tool, and grounds advice in Canadian guidelines. The handbook encourages going beyond this baseline.
- For answers, keep only content blocks with `type == "text"`, for every model. Thinking text is in blocks with `type == "thinking"` (`c.thinking`).
- Tool loops: cap the rounds, leave tools out of the final round to force an answer, and append `res.message.model_dump(exclude_none=True)` to the history.
- Structured output: `response_format={"type": "json_object", "json_schema": Model.model_json_schema()}`, then validate with Pydantic.
- Citations: pass `documents=[{"id": ..., "data": {"source": ..., "text": ...}}]` to `co.chat` and read `res.message.citations`.
- Embed with `embedding_types=["float"]` and read `.embeddings.float_`. In `co.rerank(...).results`, each `index` points back into your input list.
- Embed and rerank limits are shared by every team at the event. Index the guideline chunks once and reuse the stored embeddings, avoid tight parallel loops, and retry HTTP 429 (`TooManyRequestsError`) with exponential backoff. The recommended guideline chapters arrive with the challenge prompt.

Limits the handbook doesn't mention (checked in cohere 7.3.2 and Cohere's v2 API reference on Dec 9):
- `response_format` can't be combined with `documents=` or `tools=` in one call. Do extraction and grounded answers as separate calls.
- `strict_tools=True` makes tool calls follow the tool schema. Cohere marks it experimental, and each tool needs at least one required parameter.
- Schemas sent with `response_format`, and tool schemas sent with `strict_tools=True` (including the handbook's PatientFeatures), have limits. The top level must be an object, and every object needs at least one required field. `minimum`/`maximum`, length limits, and `allOf`/`oneOf`/`not` aren't supported, but Pydantic emits `minimum`/`maximum` for `Field(ge=..., le=...)`. Remove those from the schema you send and keep the range checks in Pydantic. In these modes, make fields that may be missing required but nullable (`x: float | None` with no default). With `response_format`, ask for JSON in the prompt.
- Cohere's docs don't list the North models for structured outputs. Test `response_format` and `strict_tools` on `north-internal-experimental` before relying on them.
- `co.parse` takes one page image per call (`document={"type": "image_url", "image_url": <data URI or URL>}`), not a PDF. Render pages to images first, or use pypdf.
- `co.embed` takes at most 96 texts per call.
- `ClientV2` silently retries 429, 408, 409, and 5xx errors twice and times out after 300 s by default. Pass `timeout=`, and `max_retries=0` when you retry yourself or measure latency, so a demo can't hang. A 429 whose body isn't JSON arrives as a plain `ApiError` with `status_code == 429`, not as `TooManyRequestsError`.
- Citations have a `type` (`TEXT_CONTENT`, `THINKING_CONTENT`, or `PLAN`) and a `content_index`. Place footnotes only from `TEXT_CONTENT` citations.
- Cohere's docs say the first few requests with a new schema or tool set are slower, but the Dec 9 tests saw no such delay for two new schemas and one new strict tool (one sequence each). Warm them up before the demo anyway, as a check that the API accepts them.
- `tool_choice="REQUIRED"` forces a tool call and `"NONE"` forces a direct answer. It's documented for Command R7B and newer, so test it on the hackathon models.
- Older examples that use `cohere.Client` (v1) need translating to `ClientV2`. Cohere's structured outputs page shows a `"schema"` key, but v2 and the handbook use `"json_schema"`, and the SDK passes a wrong key through without an error.

Tested behaviour (Dec 9, details in [docs/research/cohere-api-tests.md](docs/research/cohere-api-tests.md)):
- Command A+ rejects `thinking={"type": "disabled"}` (HTTP 400). `north-internal-experimental` accepts it, but its reasoning then spills into the visible answer (up to 4,208 words, sometimes repeating itself).
- One HTTP 422 `NO_VALID_RESPONSE_GENERATED` and one HTTP 500 came up in testing. Retry each once, then fall back or show an error.
- Extraction kept units as written and didn't invent missing values, but field placement and wording varied between runs, so normalize and validate in code. Require an exact quote for every extracted item, and check in code that it appears in the note, ignoring case and spacing (none of 174 failed). Add schema fields for what notes contain: the model kept a value the note had corrected later unmarked in 13 of 13 runs, and in the one run of a troponin note it turned "<0.01" into 0.01. A `corrected_later` flag and a `value_as_written` field, with a prompt rule written for exactly these cases, fixed both in a small test (3 of 3 and 2 of 2 runs).
- Don't set temperature to 0 for extraction. 4 of 8 such runs looped in their thinking for about 3 minutes, and some returned non-JSON despite `response_format`. At the default temperature 1 of 20 calls also looped. Check that `finish_reason` is COMPLETE, and validate with Pydantic before using the result.
- A rich extraction from a messy note took 12 to 31 s when its thinking didn't loop, and about 3 minutes when it did. Show progress, and give those calls a longer per-request timeout with `request_options={"timeout": ...}`.
- `co.parse` took 12 to 27 s per page and writes image descriptions into its markdown. Parse once and cache, and strip images, running headers, and the reference list before chunking. pypdf glued words together on a two-column journal PDF.
- Search beat sending a whole guideline chapter (4 questions, one run each). Embed the query, take the cosine top 8, and rerank to the top 3: that was at least as accurate, about twice as fast, and cited the right passages. In the practice run, though, it dropped the passage that answered one question most directly, so test retrieval on a few questions with known answers. Check that `res.message.citations` isn't empty and that each cited chunk contains the cited facts. Rerank scores aren't comparable across questions, so don't use a fixed cut-off.
- Asked plainly, the model never refused clinical requests and added no review note. With guideline excerpts it got the core rule right but added details the excerpts don't contain, and contradicted one. So: when retrieval finds nothing relevant, decline in code instead of asking the model. Compute doses and other arithmetic in code, and show the clinician-review banner in the UI yourself. The `NO_GUIDELINE_SUPPORT` system line from the tests doc can back up the code check, but it was tried only once per case and never with irrelevant excerpts, so test that before relying on it. `safety_mode` changed nothing visible.
- `thinking={"type": "enabled", "token_budget": N}` is an exact cap on thinking, and N must be at least 1. On one short extraction (2 runs), N=64 kept every field right in a third of the time. On one multi-step date question, caps of 256 and 64 were wrong in all 4 runs, and even uncapped Command A+ was right only 1 of 2, so do that kind of reasoning in code. Don't use N=1: in one run the reasoning moved into the visible answer (2,565 words, 17.9 s).
- Streaming: thinking deltas carry `text=None`, so append text only from blocks whose content-start type is "text". Cohere's tool-use citation streaming sample would raise TypeError here. In the one stream tested, each of its 3 citations arrived right after its span had streamed.
- Catch `httpx.TimeoutException` separately from `ApiError`. One clinical request hit the 60 s client timeout, and an early draft of the messy-notes test lost 9 of its 23 calls to it.

Stage 1 export (handbook 4.2 and 5.2, and Mario from Cohere on the call):
- The handbook prefers a compact JSON artifact (or XGBoost JSON or ONNX) over pickle or joblib, and Mario recommended copy-pasting a JSON payload out of HDN. JSON avoids Python and scikit-learn version mismatches and is easy to check for patient data. The format is still a team decision.
- stage1/export_linear_model.py and models/load_linear_model.py are a tested example of the JSON route for logistic regression or a linear probability model. With fake data on Dec 9, using a laptop copy of HDN's package versions, the laptop's probabilities matched scikit-learn's to about 1e-16. The exporter hasn't run in HDN itself yet, so run it there once early. They're an example, not a model decision. In scikit-learn 1.4, keep LogisticRegression's default multi_class (multinomial on a binary outcome doubles the log-odds), and use `penalty=None`, not "none", for an unpenalized model. Convert values to the model's units before scoring, because a wrong unit gives a confident wrong answer with no error.
- joblib is allowed, since the handbook's sample loader uses it, but the handbook's FAQ lists it as a cause of load failures and odd probabilities. It also needs file download from HDN, and the laptops would have to match HDN's numpy 1.25.2 and scikit-learn 1.4.0 (the repo's environment has numpy 2.x).
- HDN's research environment on Dec 9: Python 3.10.13 (conda-forge), numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, and statsmodels 0.14.1, with no xgboost. Stage 1 code must run on these, so use Python 3.10 syntax and no scikit-learn 1.5 features such as TunedThresholdClassifierCV.
- Models that store training rows (k-nearest neighbours, SVM support vectors, a vocabulary learned from the notes) would carry patient data out. Don't export those.
- Train on raw SI units, or export the exact scaler and unit conventions, so values from notes pass in directly.
- Avoid `class_weight="balanced"` if probabilities are shown, because it inflates them. Train unweighted (or calibrate) and tune the threshold instead.
- A linear probability model can predict outside 0 to 1, so clip or calibrate it before showing a probability.

## 5. Background research, by task

These are all in docs/research/, and all are background, not decisions.

- Choosing a track or product direction: track-comparison.md, then direction-evidence.md.
- Designing the interface: clinical-ui-ux-evidence.md.
- Choosing which model does which step: cohere-model-benchmarks.md. It found Command A+ strong on an independent tool-use benchmark but near the bottom of two independent clinical benchmarks, so test extraction on the synthetic notes early. It also found Cohere Transcribe supports no Indian languages and doesn't label speakers.
- Clinical background, features, and guidelines: diabetes-brief.md or heart-attack-brief.md.
- Canada-India framing: canada-india-context-brief.md.
- The pitch and the demo: pitch-playbook.md.

## 6. Working style

- The team directs the work. Explain trade-offs briefly when there's a real choice, and ask before adding a dependency or a framework.
- Keep modules small and readable.
- Get something working end to end early, then improve it, unless the team says otherwise.
- Use Python 3.10 or newer, and write scripts in Python instead of shell so they run on any laptop.
