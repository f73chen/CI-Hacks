# Start here

This folder is the whole hand-off: a working mock-up of all three views, the exact decision logic, the plan, and the issues.
Unzip it into the top level of the repository.

## What is in here

| Path | What it is |
|---|---|
| `mockup/index.html` | The three views, working, on sample data. **This is the target. Do not redesign it.** |
| `mockup/logic.js` | The exact decision logic: hold, reduce, continue, the sign rule, the nurse list order. `node mockup/logic.test.js` checks it. |
| `mockup/api.js` | The four seams where real data replaces sample data. One flag each. |
| `mockup/fixtures.js`, `fixtures/` | Sample data in the exact shapes the screen expects. |
| `server.py` | Serves the mock-up and the four endpoints. Standard library only. |
| `SPEC.md` | Every rule the three views follow, in words. |
| `AGENTS.md` | Product rules, the shared plan object, config values. |
| `rag/`, `tests/` | Starter code for guideline search with citations (Cohere Embed, Rerank, grounded chat). |
| `issues/`, `ISSUES.md`, `create_issues.sh` | The 19 issues, split across four people. |

## See it

```bash
python server.py          # then open http://localhost:8000/
```

Or open `mockup/index.html` directly. Tabs switch between Doctor, Nurse, Bedside and All three.
The demo path: Read note, answer the question, choose for empagliflozin, type an insulin dose, Sign.
Then Bedside: tap a symptom, press Call my nurse. Then Nurse: On my way, enter 3.6, Save reading. Then Doctor: Needs your review.
Two browser windows on the same machine stay in step. "Reset demo" starts over.

## Build order: connect the doctor view one step at a time

The screen is finished. The work is replacing sample data with real data, in this order.
After each step the screen must look and behave exactly as it does now.

| Step | Replace in `server.py` | With | Then set in `mockup/api.js` | Done when |
|---|---|---|---|---|
| 1. Admission note | `extract()` | Cohere reading the note (issue C1) | `LIVE.extract = true` | Pasting the Gupta note returns the same shape as `fixtures/extract.json`, including `facts.to_confirm` with the two quoted lines |
| 2. Base risk score | `predict()` | the bedside model (issues M2, M3) | `LIVE.predict = true` | The `[X.X]%` placeholders become her real numbers and reasons |
| 3. Recommendations | `decide()` | a Python port of `mockup/logic.js` `decideMeds` (issue D1) | `LIVE.decide = true` | The same inputs give the same list as `logic.js` for all three answers (none, yes, no) |
| 4. Guidelines | `explain()` | `rag/` over the four Diabetes Canada chapters (issues C2, C3) | `LIVE.explain = true` | Each passage shows the chapter, the part of it and a link, or "No support found in the four guidelines" |

Nurse and bedside views need no backend for the demo; they run on the shared state in the page.

## Prompt to paste into Claude Code or Codex

```
Read START_HERE.md, AGENTS.md and SPEC.md. Open mockup/index.html, mockup/app.js,
mockup/logic.js and mockup/api.js and read them fully before changing anything.

The UI in mockup/ is finished and is the target. Do not redesign it, rename its
fields, or change what logic.js returns. Your job is to make the four functions
in server.py real, one at a time, in the order in START_HERE.md.

Start with step 1 only. Tell me which files you will touch, make the change,
show me how to run it, and stop. I will say when to go on to the next step.

Rules that are never broken are in AGENTS.md. The two most important: every AI
suggestion cites a retrieved guideline passage that code has checked, and no
insulin amount is ever suggested.
```
