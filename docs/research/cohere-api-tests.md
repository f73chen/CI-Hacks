# Cohere API tests

> Tests run by Claude Code for Grace on Dec 9, before kickoff, with fictional notes and a public guideline. They describe how the tools behaved, not decisions. Each finding says how many runs it rests on, and the test notebooks are in Grace's prep folder, not this repo.

## Summary

- Both chat models think before they answer. Command A+ can't turn thinking off, and the fast model's answers got sloppier when it did.
- Structured extraction got units and times right and never invented a missing value, but where values landed and how they were worded changed between runs.
- co.parse turns PDF pages into clean text, but it took 12 to 27 seconds a page and writes descriptions of images into the text. Parse each guideline page once and cache it.
- Search over one guideline chapter was decent but not sharp. The reference list and logo descriptions crowded the results until they were removed.
- One request failed with HTTP 422 "No valid response generated" and worked when retried.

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
