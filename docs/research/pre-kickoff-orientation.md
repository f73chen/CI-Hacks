# Pre-kickoff orientation

> Pre-kickoff orientation by Grace, Dec 9. A snapshot for the team meeting, not kept current, except that "How it's judged" was updated when the judging rubric came out on Dec 9. A Dec 10 note on the guideline chapters was added too. After kickoff, the official challenge statement goes in docs/official/ and the team's decisions go in DECISIONS.md.

## What the team is building

Every team builds a two-stage system. Stage 1 is a classic binary ML model trained inside Health Data Nexus (HDN), a locked cloud JupyterLab. Only the trained model, its feature schema, and summary results such as metrics can leave HDN. Stage 2 is an app on the team's laptops that uses Cohere's API with that model. The handbook's baseline app reads an admission note, extracts the model's inputs, runs the model as a tool, and grounds its advice in Canadian guidelines. The handbook encourages going beyond that.

## The two challenges

Diabetes: "Design an AI system that uses patient history, laboratory tests, and medications data and automates the prescription of medications to optimize blood sugar control in the hospital."

Heart attack: "Design an AI system that identifies early warning signals of heart attacks based on patient data and facilitates early investigation and treatment."

| | Diabetes | Heart attack |
|---|---|---|
| Data | Real, de-identified records from St. Michael's general medicine ward | Synthetic general medicine encounters |
| Prediction target | Announced at kickoff, and not the published GIM task | MI present on arrival, using the first six hours |
| Free-text notes in the data | Not documented | At most one presenting-complaint note per encounter |
| Medication data | Drug classes and times, with no doses or body weight | None |
| Source of these facts | The public GIM documentation (the hackathon version may differ) | The organizers' dataset overview |

Both tracks get standardized synthetic admission notes for testing and demos, and recommended guideline chapters with the challenge prompt. Dec 10: the diabetes challenge names four Diabetes Canada chapters ([diabetes-challenge.md](../official/diabetes-challenge.md)).

## How it's judged

The judging rubric came out on Dec 9 ([judging-rubric.md](../official/judging-rubric.md)). Judges score four criteria from 1 to 5 each, for a total out of 20:

- **Clinical impact:** better patient outcomes, fewer complications, saved clinician time, or better use of resources. A 3 is a "clear problem; moderately impactful solution", and a 5 is "clear value to a pressing problem".
- **Prediction task:** the Stage 1 model, scored against the organizers' benchmark. A 3 "matches benchmark", and a 5 "substantially exceeds benchmark". "Major flaws (e.g., data leakage)" score a 1.
- **Use of Cohere:** a 1 is a "basic chat interface with shaky outputs", a 3 is "multiple features, some tool use", and a 5 is a "cohesive multi-feature design" with "useful agentic processes".
- **Creativity, originality, and ambition:** fresh framing, non-obvious combinations of features, and the scope taken on. A 3 has "some clever ideas" and "moderate challenges and iteration", and a 5 shows "clear persistence and growth".

There's no separate presentation score. The prediction task is a quarter of the score whichever direction the team picks.

On the orientation call, Prof Sen described judging in two parts. The modelling has to make sense, and the "AI dashboard, which is kind of the main thing" is where judges look for the story. That seems to mean the whole Stage 2 app. If it isn't useful to a physician or patient, "you haven't done the challenge."

## Timeline

Hacking runs Thursday 4:00 to 7:30 PM and Friday 8:45 AM to 1:00 PM. Final submissions and pitch prep start at 1:00 PM Friday, demos at 2:00 PM, and judging at 3:15 PM.

## What the research found

This is background evidence, not a set of decisions. The sources are in the linked docs.

- Clinicians override 46 to 96% of alerts. Deployed systems set their thresholds against staff workload.
- Sign-off is easy to rubber-stamp. Physicians accepted 752 of 760 AI insulin recommendations in one trial.
- Every tool with outcome evidence ran a fixed pipeline, and the evidence on models checking each other is mixed.
- Command A+ does well on an independent tool-use benchmark but ranks near the bottom on two independent clinical benchmarks, so extraction needs early testing on the synthetic notes.
- Diabetes: in England's 2019 national audit, two in five insulin-treated inpatients' charts had an insulin error, and 7% of inpatients with diabetes had a severe low within a week. No Canadian or Indian equivalent was found.
- Heart attack: in a randomized trial, AI-ECG alerts to physicians cut 90-day deaths from 4.3% to 3.6%. That model predicted death risk, not MI.
- Heart attack: a more sensitive troponin test found more heart injury but didn't reduce MI or cardiovascular death at one year (High-STEACS, 48,282 patients). The tools with outcome evidence paired a flag with a next step.

## Questions for the team meeting

1. Which track?
2. Which user and moment, and who acts on the output?
3. How much automation, and how agentic?
4. Which error direction matters more: catching more cases, or safely ruling out?
5. Who owns Stage 1, Stage 2, the interface, the pitch, and the shared feature list between the stages?
6. What would make us change direction after the 3:30 PM challenge briefing?

## Read more

- [track-comparison.md](track-comparison.md) puts both tracks side by side, with product directions and the evidence behind them.
- [direction-evidence.md](direction-evidence.md), sections 1 and 7 (about 6 minutes)
- [clinical-ui-ux-evidence.md](clinical-ui-ux-evidence.md), sections 1 and 3 (about 5 minutes)
- The [diabetes](diabetes-brief.md) and [heart attack](heart-attack-brief.md) briefs, sections 1 and 2 (about 5 minutes each)
