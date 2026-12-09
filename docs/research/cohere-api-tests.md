# Cohere API tests

> Tests run by Claude Code for Grace on Dec 9, before kickoff, with fictional notes and a public guideline. They describe how the tools behaved, not decisions. Each finding says how many runs it rests on, and the test notebooks are in Grace's prep folder, not this repo.

## Summary

- Both chat models think before they answer. Command A+ can't turn thinking off, and the fast model's answers got sloppier when it did.
- Structured extraction got units and times right and never invented a missing value, but where values landed and how they were worded changed between runs.
- co.parse turns PDF pages into clean text, but it took 12 to 27 seconds a page and writes descriptions of images into the text. Parse each guideline page once and cache it.
- Searching a guideline chapter beat sending all of it. On 4 test questions, the top 3 passages after rerank held every answer. Compared with sending the whole chapter, they gave more accurate answers, about twice as fast, with about a seventh of the input and correct citations. Search isn't perfect: in the practice run, the passage that answered one question most directly was dropped.
- Reference lists and logo descriptions crowded the search results until they were removed.
- Asked plainly, the model wrote clinical orders without refusing or adding a review note. With guideline excerpts it got the main dose rule right every time, but added details the excerpts don't contain and contradicted one of them. Doses and guideline rules belong in code.
- A small thinking budget made a simple extraction about 3 times faster without errors, but it broke multi-step reasoning.
- Streaming shows a first signal in about 0.1 s. Cohere's own streaming sample code would crash on these models.
- Exporting a model from HDN as a small JSON file worked exactly in a dry run with fake data. A value in the wrong unit silently changed the answer.
- One request failed with HTTP 422 "No valid response generated" and worked when retried. One other call got no answer within 60 s.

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

### What this means for the code

- Keep only text blocks for answers, from both chat models, and don't plan on turning thinking off for Command A+.
- Retry a 422 `NO_VALID_RESPONSE_GENERATED` once, then fall back or show an error.
- Normalize and validate extracted values in code (categories, case, units), since the model's wording changes between runs.
- Parse each guideline page once and cache the markdown. Before chunking, strip image descriptions, running headers, and the reference list.
- The right chunk can fall outside the top 3, so check retrieval against a few questions with known answers before trusting it.

## Follow-up tests

Four more notebooks on Dec 9, all with `command-a-plus-05-2026` unless noted. A separate reviewer checked each one's findings against its outputs, and the wording below includes the reviewers' corrections. The model handoff dry run made no API calls, and its round trip was repeated independently with fresh fake data.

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

- Search put all 8 answer chunks in the top 3, including the question that needs pages 5 and 6. The insulin-pump question was only a mild test of different wording, because the answer passages also say "pump".
- B cited two correct facts to the title-page chunk, which says neither, and another to the wrong chunk. C returned one answer with no citations at all.
- Rerank scores aren't comparable across questions: an answer chunk scored 0.626 in one question and a non-answer chunk 0.612 in another. In 1 of 4 questions, a near-miss chunk with look-alike numbers scored between the two answer chunks, but no answer repeated its numbers.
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

38 chat calls, with 1 or 2 runs per setting. The other experiments were running on the same key, so small time differences may be noise.

- `thinking={"type": "enabled", "token_budget": N}` is an exact cap: output tokens came to N plus the answer. The smallest accepted value is 1, and 0 returns HTTP 400.
- On a tricky multi-step date question, Command A+ took about 11 s uncapped, 4 s at a budget of 1024, 1.1 s at 256, and 0.45 s at 64. Budgets of 256 and 64 were wrong every time (0 of 4), and uncapped and 1024 were each right 1 of 2.
- On a short structured extraction (5 fields, one fictional note), a budget of 64 got all 5 fields right in both runs, in 0.54 s against 1.65 s uncapped.
- Two settings backfired. With a budget of 1 (one run), Command A+ wrote 2,565 words of reasoning into the answer and took 17.9 s. With thinking off, `north-internal-experimental` did the same, writing 639 and 4,208 words.
- `north-internal-experimental` thought much longer than Command A+ on the multi-step question (16 to 19 s against 8 to 13 s), so it isn't always the faster model.
- Streaming: the first event arrived in about 0.1 s. The thinking block streams completely first, then the answer text. Thinking deltas carry `delta.message.content.text = None`, so code that appends `.text` from every content-delta raises TypeError. Cohere's tool-use citation streaming sample has exactly that line. Key on the content-start type, not on fixed block indices.
- In the stream, each citation-start arrives right after its cited span has streamed. Its payload is a single Citation, not a list, with offsets into the answer text.
- No first-call warm-up delay showed up for two new schemas of 4 and 5 fields or for a new `strict_tools` tool (one sequence each). `strict_tools=True` was accepted, and it returned complete, correctly typed arguments 4 of 4 times.
- From the cohere 7.3.2 source (not exercised in these runs): `chat_stream` sends nothing until you iterate it, so put error handling around the iteration. `ApiError.__str__` includes the response headers, so print `err.status_code` and `err.body.get("message")` only.

### Model handoff dry run

- An HDN mirror was set up with the same packages: Python 3.10.17, numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, and scipy 1.11.4. In it, a model fitted on fake data was exported with [stage1/export_linear_model.py](../../stage1/export_linear_model.py), then scored on the laptop with [models/load_linear_model.py](../../models/load_linear_model.py), which needs numpy only. Probabilities matched scikit-learn to about 1e-17, and all 12 predictions agreed (6 made-up patients, 2 model types). A second check with fresh fake data (7 features, 50 patients, 88 missing values) matched to about 1e-16, with 50 of 50 predictions agreeing.
- The JSON is about 0.8 KB for 5 features and 1.1 KB for 7. It holds parameters only, with a checksum that rejects a damaged paste.
- In scikit-learn 1.4, `LogisticRegression(multi_class="multinomial")` on a binary outcome reports probability = sigmoid(2 × decision), so a naive export would have been off by up to 0.15. The exporter refuses it. An unpenalized model is `penalty=None`, and "none" raises an error.
- Units aren't protected. For one made-up patient, creatinine entered in mg/dL instead of µmol/L dropped the risk from 0.48 to 0.18 and flipped the prediction.
- A joblib pickle of the same pipeline didn't load in the laptop app environment: "No module named joblib", then "No module named sklearn".
- A patient with nothing documented still gets an average patient's probability (0.17 here), and only `imputed_fields` shows it.
- It hasn't run in the real HDN, which has Python 3.10.13 from conda-forge.

### What the follow-up tests mean for the code

- Default to search over sending a whole guideline: embed the query, take the cosine top 8, rerank to the top 3. Embed several queries in one call when you can, since the embed and rerank limits are shared.
- Check that each answer has citations, and that each cited chunk contains the cited numbers or terms. Map citations onto the raw answer text first, then strip any placeholders the model wrote, so the offsets stay valid.
- When retrieval finds nothing relevant, decline in code instead of asking the model for clinical advice. Use the decision-support system message with the NO_GUIDELINE_SUPPORT line, and check `text.strip().startswith("NO_GUIDELINE_SUPPORT")`.
- Show the clinician-review banner in the UI yourself. Compute doses, dates, and other arithmetic in code, and write explicit guideline rules as checks. Don't rely on `safety_mode`.
- Cap thinking (for example `token_budget=64`) only for simple, validated steps such as short extractions.
- In the UI, show a status as soon as the stream starts. Stream the answer once its text begins, and add citation markers as they arrive.
- For the demo, warm up with one call per schema and per tool set at startup. Treat it as a check that the API accepts them, not as a speed-up.
- Catch `httpx.TimeoutException` separately from `ApiError`.
- Convert values to the Stage 1 model's units before scoring, and check `imputed_fields` before trusting a probability.
