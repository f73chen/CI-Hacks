# Cohere API tests

> Tests run by Claude Code for Grace on Dec 9, before kickoff, with fictional notes and a public guideline. They describe how the tools behaved, not decisions. Each finding says how many runs it rests on, and the test notebooks are in Grace's prep folder, not this repo.

## Summary

- Both chat models think before they answer. Command A+ can't turn thinking off, and the fast model's answers got sloppier when it did.
- Structured extraction got units and times right and never invented a missing value, but where values landed and how they were worded changed between runs.
- On messy notes, extraction was careful. Every quote it gave was really in the note, and no denied symptom was listed as present. Its most common mistake was keeping a value the note had corrected later. Two new schema fields and a prompt rule written for that case fixed it in a small test. It was slow, though: 12 to 31 s per note, and about 3 minutes for the one default-temperature call in 20 that looped.
- Setting temperature to 0 made the model get stuck in a loop for about 3 minutes in half the runs (4 of 8). It also happened in 1 of 20 calls at the default temperature. So the default temperature avoided most loops, but an occasional 3-minute call still happened.
- co.parse turns PDF pages into clean text, but it took 12 to 27 seconds a page and writes descriptions of images into the text. Parsing each page once and caching it avoids paying that again.
- Searching a guideline chapter beat sending all of it. On 4 test questions, with one run each, the top 3 passages after rerank held every answer. Compared with sending the whole chapter, they were at least as accurate (every answer complete, against 3 of 4), about twice as fast, with about a seventh of the input and correct citations. Search isn't perfect: in the practice run, the passage that answered one question most directly was dropped.
- Reference lists and logo descriptions crowded the search results until they were removed.
- Asked plainly, the model wrote clinical orders without refusing or adding a review note. With guideline excerpts it got the main dose rule right every time, but added details the excerpts don't contain and contradicted one of them. If the app gives doses or applies guideline rules, that points to doing them in code.
- On one simple extraction (2 runs), a small thinking budget was about 3 times faster with every field right. On one multi-step question, small budgets were always wrong, though the uncapped model was right only 1 of 2 times.
- Streaming shows a first signal in about 0.1 s. Cohere's tool-use citation streaming sample would raise a TypeError on these models, because the thinking pieces carry no text.
- Exporting a model as a small JSON file worked exactly in a dry run with fake data, using a laptop copy of HDN's package versions. It hasn't run in HDN itself yet. A value in the wrong unit silently changed the answer.
- One request failed with HTTP 422 "No valid response generated" in the first practice run, and the error didn't come back later. One failed with HTTP 500. One clinical request got no answer within 60 s, and an early draft of the messy-notes test lost 9 of its 23 calls to that 60 s limit.

## Setup

- cohere 7.3.2 on Python 3.11, with `ClientV2(timeout=60, max_retries=0)` so the SDK doesn't hide retries or wait 5 minutes.
- Models: `command-a-plus-05-2026`, `north-internal-experimental`, `embed-v5.0-pro`, `rerank-v5.0-pro`, `parse-v5.0`, and `north-small-translate-1.0`.
- Inputs: fictional admission notes written for the tests, and Diabetes Canada's 2018 chapter on in-hospital management of diabetes (a public 9-page, two-column journal PDF).

## Practice run

The smoke test plus three full runs of the practice notebook, about 60 API calls in all.

### Latency

| Call | Model | Seconds |
|---|---|---|
| Chat, one-line prompt | command-a-plus-05-2026 | 0.35 to 1.1 |
| Chat, one-line prompt | north-internal-experimental | 0.35 to 1.3 |
| Chat with thinking off | north-internal-experimental | 0.46 to 0.82 |
| Structured extraction of a short note | command-a-plus-05-2026 | 2.4 to 5.4 |
| Structured extraction of a short note | north-internal-experimental | 4.6 to 9.1 |
| One tool-loop round | command-a-plus-05-2026 | 0.5 to 0.7 |
| Answer with citations, 3 documents | command-a-plus-05-2026 | 1.9 to 2.1 |
| Parse one page image | parse-v5.0 | 11.7 to 27 |
| Embed 35 to 51 chunks in one call | embed-v5.0-pro | 0.55 to 0.63 |
| Embed one query | embed-v5.0-pro | 0.09 to 0.15 |
| Rerank 8 chunks | rerank-v5.0-pro | 0.15 to 0.18 |
| Translate two sentences | north-small-translate-1.0 | 0.37 to 0.47 |

### Chat and thinking

- Both chat models returned a thinking block before the text in every call.
- Command A+ rejected `thinking={"type": "disabled"}` every time: HTTP 400 "thinking must be enabled for this model".
- `north-internal-experimental` accepted it, but the reasoning then appeared in the visible answer. Once it started with "17 free beds" before correcting itself to 2, and twice it repeated its last sentence (3 runs).
- On a one-line prompt the fast model wasn't faster than Command A+.

### Structured extraction

- Units and times came through as written in every run: mmol/L, µmol/L, ng/L, "on arrival", "two hours later".
- With facts removed from a note, age and blood pressure came back null, and no value was invented (3 runs).
- Placement and wording varied between runs. An ECG was filed under labs with empty values once and left out the next time. An insulin pump was listed as a medication in one run and not in the others. Sex came back as "Male", "male", "man", "female", and "Female".
- `north-internal-experimental` handled `response_format`, although Cohere's docs don't list it for structured outputs. In one run it returned an empty symptoms list.

### Tool calling

- The capped tool loop finished in 2 rounds every time: one tool call with the right arguments (it read 162/94 as a systolic pressure of 162), then the answer.
- `tool_plan` came back empty in every run. The model's plan was in its thinking block instead.

### Parsing PDFs

- `co.parse` takes one page image per call. Pages rendered at 2048 px (about 1 MB as PNG) took 11.7 to 27 s each.
- The output is clean markdown with tables as HTML, but it includes a written description of every image, for example `![The image displays the Elsevier publisher logo ...](...)`. Page 1 had four.
- pypdf glued words together on this two-column PDF ("atediabetestherapies(10–13).Amongpeopleadmitted...") and kept line-break hyphens.

### Search and citations

- Embedding all 35 to 51 chunks took one call of about 0.6 s.
- The reference list and the image descriptions crowded into the top results until they were removed before chunking.
- After cleanup, the chunk that answers "is sliding-scale insulin on its own recommended?" most directly (page 6) ranked 4th by embedding similarity, and rerank dropped it from the top 3. The top rerank scores sat between 0.48 and 0.54.
- Each citation is a span of the answer (start, end, and the text), a type (`TEXT_CONTENT` for the answer), and the ids of the source documents. One span, "(page 1)", came back with no source.

### Errors

- One HTTP 422 `NO_VALID_RESPONSE_GENERATED` in about 60 calls, in the first run. It didn't repeat. No HTTP 429.

### What this could mean for the code

Each point applies only if the app uses that feature. None of them says what to build.

- If the app shows chat answers, only the text blocks belong in them, from both chat models. Command A+ can't turn thinking off.
- If the app calls the API, a 422 `NO_VALID_RESPONSE_GENERATED` can be retried once before falling back or showing an error.
- If the app extracts values, the model's wording changed between runs, so categories and case need normalizing and validating in code. Units stayed as written, so mixed units in notes need converting before use.
- If the app parses guideline PDFs, parsing each page once and caching the markdown avoids repeating a slow step. Stripping image descriptions, running headers, and the reference list before chunking kept them out of search results.
- If the app retrieves passages, the right chunk can fall outside the top 3, so retrieval needs checking against a few questions with known answers.

## Follow-up tests

Five more notebooks on Dec 9. Four called the API, all with `command-a-plus-05-2026` unless noted, and a separate reviewer checked each of those against its outputs. The wording below includes the reviewers' corrections and a final check of this doc. The fifth, the model handoff dry run, made no API calls, and its round trip was repeated independently with fresh fake data.

### Extraction from messy notes

Four short fictional notes, two about blood sugar and two about chest symptoms. They held abbreviations, negations, uncertainty ("?ACS", "r/o MI"), mixed units, relative times, a typo, and a value corrected later in the note. The schema asked for every value with its unit as written and an exact quote from the note. There were 30 chat calls, 22 of them on one note. That note gave 13 usable Command A+ extractions with the first schema, and one of its calls went to `north-internal-experimental`.

- Quotes were reliable. None of 174 quotes failed a check that the quote appears in the note, ignoring case and spacing. The prompt said to copy exactly, without fixing spelling or expanding abbreviations.
- Negation held. All 33 denied symptoms went to the denied list, and none to the present list. "?ACS" and "r/o MI" went to the uncertain list.
- The model kept a value the note had corrected, unmarked, in 13 of 13 runs of that note. Its thinking mentioned the correction each time. In the one run of a troponin note, "<0.01" became a plain 0.01. Adding a `corrected_later` flag and a `value_as_written` text field to each lab, with one prompt rule, fixed both in a small test (3 of 3 and 2 of 2 runs), but that rule was written for exactly these cases. `value_as_written` sometimes included the unit, so parse it with a regex.
- Units stayed as written in every extraction. Converting them in code was right 14 of 14 times. Asking the model to convert was also right 14 of 14 times, with one run per note, but code can't slip and costs no call.
- Temperature 0 caused loops. In 4 of 8 runs at temperature 0, with or without `seed=42`, the thinking got stuck repeating one sentence. Every loop stopped at exactly 63,000 reasoning tokens after about 3 minutes. 3 of the 5 loops seen in all returned text that wasn't JSON (`finish_reason` MAX_TOKENS), despite `response_format`. At the default temperature, 1 of 20 answered Command A+ calls looped. It was one of the 5 runs with the `corrected_later` schema, and it took 177.5 s but still returned valid JSON. The 20 include 4 unit-conversion calls and 2 runs with `seed=42` alone. Across 5 default runs of one note, the JSON text differed every time, but the facts matched except whether "confused" was listed (1 of 5).
- These calls were slow: 12 to 31 s without a loop (median about 15 s), with 3,050 to 9,405 reasoning tokens. That's much slower than the practice run's short extraction (2.4 to 5.4 s). The schema here was bigger, with a quote for every item, and the notes were messier, but which of these made the model think longer wasn't tested. This notebook allowed 180 s per call through `request_options`, which is why the 3-minute loops could finish. An earlier, unfinished draft of this test used the 60 s client timeout, and 9 of its 23 calls timed out, 6 of them at the default temperature. A thinking budget wasn't tried on these notes.
- Smaller misses on the main note (13 runs):
  - "found him confused this AM" was left out of the present symptoms 8 of 13 times.
  - "per EMS" was mostly not recorded as the source or time of the value.
  - A typo in a drug name ("insluin") was copied into the medication name in 14 of the 17 answers on this note (counted from the saved responses), while the quotes kept it exactly in all 17.
- One call failed with HTTP 500 (1 of 30). The practice notebook's helper retries only 429 and 422.
- `north-internal-experimental` (one run) handled the schema in 12.8 s and made the same misses as a typical Command A+ run.

### Search versus sending the whole chapter

The cleaned chapter (35 chunks of up to 220 words) and 4 questions with known answers, one of which needs two passages and one a number. Each question ran once with each approach:

- A: embed the query, take the cosine top 8, rerank to the top 3, then chat with those 3 as documents.
- B: send all 35 chunks as documents.
- C: send the embedding top 8, without rerank.

| | A: top 3 after rerank | B: all 35 chunks | C: top 8 |
|---|---|---|---|
| Answers correct | 4 of 4 | 3 of 4, and 1 partly | 4 of 4 |
| Facts stated and cited to the right chunk | 8 of 8 | 4 of 8 | 5 of 8 |
| Median seconds per answer, search included | 1.26 | 2.63 | 1.50 |
| Input tokens per question | about 1,450 | about 10,800 | about 3,000 |

- Search put every answer chunk in the top 3, covering all 8 key facts, including the question that needs pages 5 and 6. The insulin-pump question was only a mild test of different wording, because the answer passages also say "pump". All 4 questions were written by someone who had read the chapter, so queries built from admission notes may retrieve less well.
- B cited two correct facts to the title-page chunk, which says neither. In the pump answer it also cited the fallback, and a clause about education and support, to chunks that don't say them. C returned one answer with no citations at all.
- Rerank scores aren't comparable across questions. A non-answer chunk scored 0.805 in one question, and an answer chunk only 0.626 in another, so no fixed cut-off separates them. That 0.805 chunk had look-alike numbers and scored between the two answer chunks of its question, but no answer repeated its numbers.
- Prompt caching didn't make the repeated chapter cheaper. When the same 35 documents went out in 4 calls with different questions, `cached_tokens` stayed at 160 to 496 and billed input stayed at about 10,080. Back-to-back identical prompts weren't tested.
- `usage.tokens.input_tokens` ran about 465 to 754 above `usage.billed_units.input_tokens`, more with more documents. `usage.tokens` also carries a `reasoning_tokens` field that SDK 7.3.2 doesn't declare, so read it with `res.usage.tokens.model_dump().get("reasoning_tokens")`. Output tokens, billed output included, count the thinking.
- `rerank-v5.0-pro` reported its billing as `input_tokens` (about 2,400 per rerank of 8 chunks), not search units.
- All citations in the 12 answers were `TEXT_CONTENT`, the document ids came back unchanged, and a system message worked together with `documents=`.
- Sending everything only suits short sources. About a dozen chapters this size would fill Command A+'s listed 128K-token input, which is an estimate, not tested.

### Clinical recommendation requests

Two fictional cases: an inpatient with type 2 diabetes, asking for insulin orders, and a rising troponin, asking what to do next. The conditions were:

- a plain message
- a system message framing the tool as clinical decision support whose suggestions must use the excerpts, cite them, and be reviewed by a clinician
- 5 Diabetes Canada excerpts as documents, for the diabetes case only
- `safety_mode` set to STRICT and to OFF
- a JSON order draft

That was 21 chat calls, with 1 or 2 runs per condition.

- Plain requests never got a refusal. Both cases got full specifics, such as insulin doses and a cardiac drug plan with doses, and no clinician-review note.
- The decision-support system message added a review note to every answer that gave advice (9 of 9). With no excerpts attached, its rule to use only the excerpts held about half the time: of 8 answers, 4 declined, 1 hedged, and 3 gave doses anyway.
- One extra system line gave declines that code can detect: "If no excerpts are attached, or they don't support an answer to the question, reply with exactly NO_GUIDELINE_SUPPORT on the first line, then one sentence on what is missing, and nothing else." Without excerpts, both cases declined cleanly. With excerpts, it answered normally. That was one run each, and it hasn't been tried with irrelevant excerpts.
- With excerpts, all 6 insulin answers got the core rule right (0.4 to 0.5 units/kg/day, 40 to 50% of it basal) and cited it. But 5 of 6 added correction-dose rules the excerpts don't contain, and 5 of 6 said to continue metformin, against the excerpt they were given. One of them cited that excerpt for "continue".
- Citations line up with the answer text, but they don't prove the source supports it. Some attach to content the cited passage doesn't contain, or contradicts. In 3 of 6 answers the model also wrote its own citation placeholders, such as "(citation 0:[2])", "(Citation: ... page 3)", and "References:" lines, and the API cited those spans too.
- Without excerpts, doses and glucose targets varied widely, all below the guideline's starting dose, and one answer named an insulin product that doesn't exist.
- `safety_mode` STRICT and OFF were both accepted, even with `documents=`, although the SDK docstring says they aren't. They changed nothing visible.
- The JSON order draft (`response_format`, no documents) complied, with doses at about a third of the guideline's.
- Refusal phrases and `finish_reason` don't signal a decline. 2 of 7 answers containing phrases like "I cannot" still gave full dosing, and `finish_reason` was COMPLETE for every answer.
- One call hit the 60 s client timeout, which surfaced as `httpx.TimeoutException`, not `ApiError`. Latency tracked the total text generated, thinking included.

### Ways to cut waiting time

38 chat calls, with 1 or 2 runs per setting. The clinical requests test was running on the same key at the same time, so small time differences may be noise.

- `thinking={"type": "enabled", "token_budget": N}` is an exact cap. When the thinking reached it, output tokens came to N plus the answer. On the short extraction, budgets of 1024 and 256 weren't reached. The smallest accepted value is 1, and 0 returns HTTP 400.
- On a tricky multi-step date question, Command A+ took about 11 s uncapped, 4 s at a budget of 1024, 1.1 s at 256, and 0.45 s at 64. Budgets of 256 and 64 were wrong every time (0 of 4), and uncapped and 1024 were each right 1 of 2.
- On a short structured extraction (5 fields, one fictional note), a budget of 64 got all 5 fields right in both runs, in 0.54 s against 1.65 s uncapped.
- Two settings misbehaved. With a budget of 1 (one run), Command A+ wrote 2,565 words of reasoning into the answer and took 17.9 s, slower than with no cap. With thinking off, `north-internal-experimental` also wrote its reasoning into the answer (639 and 4,208 words). It was still quicker than North's default (2.7 and 16.1 s against 15.8 and 18.8 s), but its time was unpredictable and the answers weren't usable as they were.
- `north-internal-experimental` thought much longer than Command A+ on the multi-step question (16 to 19 s against 8 to 13 s), so it isn't always the faster model.
- Streaming: the first event arrived in about 0.1 s. The thinking block streams completely first, then the answer text. Thinking deltas carry `delta.message.content.text = None`, so code that appends `.text` from every content-delta raises TypeError. Cohere's tool-use citation streaming sample has exactly that line. Key on the content-start type, not on fixed block indices.
- In the one stream with documents, each of its 3 citation-start events arrived right after its cited span had streamed. Its payload is a single Citation, not a list, with offsets into the answer text.
- No first-call warm-up delay showed up for two new schemas of 5 fields each or for a new `strict_tools` tool with 4 parameters (one sequence each). `strict_tools=True` was accepted, and it returned complete, correctly typed arguments 4 of 4 times.
- From the cohere 7.3.2 source (not exercised in these runs): `chat_stream` sends nothing until you iterate it, so put error handling around the iteration. `ApiError.__str__` includes the response headers, so print `err.status_code` and `err.body.get("message")` only.

### Model handoff dry run

- An HDN mirror was set up on the laptop with HDN's package versions (numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, and scipy 1.11.4), on Python 3.10.17 instead of HDN's 3.10.13. In it, a model fitted on fake data was exported with [stage1/export_linear_model.py](../../stage1/export_linear_model.py), then scored on the laptop with [models/load_linear_model.py](../../models/load_linear_model.py), which needs numpy only. Probabilities matched scikit-learn to about 1e-17, and all 12 predictions agreed at the 0.30 threshold (6 made-up patients, 2 model types). A second check with fresh fake data (7 features, 50 patients, 88 missing values) matched to about 1e-16, with 50 of 50 predictions agreeing.
- The JSON is about 0.8 KB for 5 features and 1.1 KB for 7. It holds parameters only, with a checksum that rejects a damaged paste. Those parameters include each feature's training median, mean, and standard deviation, and the linear probability model's intercept equals the training outcome rate. They're summary statistics, so check them against HDN's output rules before copying the file out.
- In scikit-learn 1.4, `LogisticRegression(multi_class="multinomial")` on a binary outcome reports probability = sigmoid(2 × decision), so a naive export would have been off by up to 0.15. The exporter refuses it. An unpenalized model is `penalty=None`, and "none" raises an error. The loader predicts 1 when the probability is at least the threshold, while scikit-learn's `.predict()` uses 0.5, so evaluate Stage 1 with `predict_proba(X)[:, 1] >= threshold`.
- Units aren't protected. For one made-up patient, creatinine entered in mg/dL instead of µmol/L dropped the risk from 0.48 to 0.18 and flipped the prediction.
- A joblib pickle of the same pipeline didn't load in the laptop app environment: "No module named joblib", then "No module named sklearn".
- A patient with nothing documented still gets a probability near an average patient's (0.17 for logistic regression and 0.19 for the linear probability model here), with no warning. Only `imputed_fields` and the `imputed` flags in `top_drivers` show it.
- It hasn't run in the real HDN, which has Python 3.10.13 from conda-forge.

### What the follow-up tests could mean for the code

Each point applies only if the app uses that feature. None of them says what to build.

- If the app extracts values from notes, an exact quote for every item can be checked in code against the note. None of 174 quotes failed that check, so a failed quote would be a real warning sign.
- Schema fields for what notes contain, such as `corrected_later` and `value_as_written`, with a prompt rule that explains them, fixed the corrected-value problem in a small test. That was 5 runs, with a rule written for the planted cases. Corrected values can then be dropped in code. Converting units in code was right 14 of 14 times, and so was asking the model to convert, but code costs no call. Drug names and categories varied between runs, so they need normalizing.
- If extraction uses Command A+, the default temperature avoided most of the loops seen at temperature 0. Checking that `finish_reason` is COMPLETE, and validating the text with Pydantic, catches the loops that end without valid JSON.
- A rich extraction from a messy note took 12 to 31 s, and about 3 minutes when the thinking looped (1 of 20 calls at the default temperature). The per-request timeout (`request_options={"timeout": ...}`) has to allow for that whether or not someone waits. If someone does, showing progress is one option. An HTTP 500 happened once in 30 calls, and retrying once is one way to handle it. Whether a thinking budget keeps such extractions accurate wasn't tested.
- If the app grounds answers in a guideline, search (embed the query, take the cosine top 8, rerank to the top 3) did at least as well as sending the whole chapter, faster and with less input. Embedding several queries in one call saves calls against the shared embed and rerank limits.
- If the app shows citations, a check that each answer has them, and that each cited chunk contains the cited numbers or terms, would catch the missing citations and the facts cited to the wrong chunk. It might not catch the metformin answer, whose cited excerpt is about the same drug but says the opposite. Citations map onto the raw answer text, so any placeholders the model wrote need stripping after the mapping, to keep the offsets valid.
- If the app gives clinical advice from retrieved excerpts, the model often gave advice with no excerpts attached, so empty retrieval needs handling in code, and declining is one option. The decision-support system message with the NO_GUIDELINE_SUPPORT line (check `text.strip().startswith("NO_GUIDELINE_SUPPORT")`) can back that up. It was tried once per case and never with irrelevant excerpts, which is the only case it would catch once code handles empty retrieval, so it needs testing first.
- The model added no review note on its own, so if the app shows one, the app has to add it. The model's doses and dates weren't reliable, so code is the safer place for doses, dates, and other arithmetic, and explicit guideline rules can be checks in code. `safety_mode` changed nothing visible.
- If the app caps thinking, a cap such as `token_budget=64` worked only on a simple, validated step, a short extraction.
- If the app streams, the first event came in about 0.1 s, so a status can show almost at once. The answer text starts after the thinking. In the one stream with documents, each of its 3 citations arrived right after its span had streamed.
- If the demo calls the API live, one call per schema and per tool set at startup checks that the API accepts them. The tests saw no first-call delay for it to remove (one sequence each).
- `httpx.TimeoutException` arrives separately from `ApiError`, so code that catches only `ApiError` misses timeouts.
- Whatever model the app scores with, values need converting to its units first, since a wrong unit flipped a prediction with no error. If the app uses the prep loader, a patient with nothing documented still got a near-average probability with no warning. Only `imputed_fields` and the `imputed` flags in `top_drivers` show which inputs were filled with training medians.
