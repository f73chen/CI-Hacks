# Track Comparison

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement may change what applies.

Facts and options for the team call. It doesn't recommend a track. Section 4 lays out product directions with the evidence behind them, so the team can choose with that evidence in view. Nothing there is decided, and Thursday's challenge briefing may change what fits. Supporting evidence is in the other research docs in this folder, including [direction-evidence.md](direction-evidence.md). The judging rubric is in [judging-rubric.md](../official/judging-rubric.md).

**Labels:**
- [Rubric] marks the organizers' scoring.
- [Research] marks published evidence.
- [Tested] marks Grace's Dec 9 coding tests, run by Claude Code.
- [Option] marks open choices.

---

## 1. What each track asks

**Diabetes** (official challenge statement)
> Design an AI system that uses patient history, laboratory tests, and medications data and automates the prescription of medications to optimize blood sugar control in the hospital.

**Heart attack** (official challenge statement)
> Design an AI system that identifies early warning signals of heart attacks based on patient data and facilitates early investigation and treatment.

The heart attack dataset's documentation defines its prediction task: identify encounters where an acute MI was present on arrival, using only information available in the first six hours.

**Both tracks (handbook):**
- **Baseline Stage 2 flow:** read an unstructured note, extract the model's inputs, run the Stage 1 model, and ground the advice in Canadian guidelines.
- **Beyond the baseline:** the handbook encourages going further. Its three examples are transparent risk-factor explanations, flagging missing labs, and proactive guideline-grounded workflows for clinicians or patients.

## 2. What we know and don't know

| | Diabetes | Heart attack |
|---|---|---|
| Data | Real, de-identified records from St. Michael's general medicine ward | Synthetic records of general medicine encounters |
| Size | Over 22,000 encounters, 2011 to 2019, per the public docs (the split files they list total 20,366) | 15,000 encounters: 9,000 train, 3,000 validation, 3,000 test (labels held back) |
| Prediction target | Not yet announced. Organizers say it isn't the published GIM task. Dec 10: the diabetes challenge defines it as hypoglycemia in the first 72 hours ([diabetes-challenge.md](../official/diabetes-challenge.md)) | Defined: MI present on arrival, using the first 6 hours |
| Known before Thursday | Table structure, from the public documentation | Table structure and the target, from the dataset overview |
| Free text in the data | Not documented | Yes, a presenting-complaint note per encounter |
| Medication data | Drug class codes (AHFS) and times. No doses, routes, or drug names, and no body weight anywhere | Not part of the dataset |
| Notable data features | Glucose readings over time from several sources, 165 order flags (mostly imaging, plus consults, diet orders including nothing by mouth, and protocol orders), creatinine, and ready-made tables in normalized 8-hour windows | Labs with both collection and result times, units on lab and vital rows, five hospitals, at most one ECG per encounter, imaging orders (no results) |
| Privacy | Same HDN rules for both. Organizers stressed extra care because this is real, de-identified patient data | Same HDN rules for both |
| Demo inputs | Standardized synthetic notes from the organizers (both tracks) | Same |
| Guidelines | Recommended chapters provided with the challenge prompt (both tracks). Dec 10: the diabetes challenge names four Diabetes Canada chapters ([diabetes-challenge.md](../official/diabetes-challenge.md)) | Same |

## 3. Things to weigh

None of these is weighted. Different teams will reasonably land in different places.

- **The judging rubric** [Rubric]: four criteria with equal weight, each scored 1 to 5.
  - **Clinical impact** counts patient outcomes, complications, clinician time, and resource use.
  - **The prediction task** is scored against the organizers' benchmark, and leakage scores a 1. It's a quarter of the score whichever direction the team picks.
  - **Use of Cohere** gives a 5 for a "cohesive multi-feature design" with "useful agentic processes", and a 1 for a "basic chat interface with shaky outputs".
  - **Creativity, originality, and ambition** rewards fresh framing, non-obvious combinations of features, the scope taken on, and visible iteration ("persistence and growth").
- **Team skills and interests:** time-series wrangling, text features, app building, clinical familiarity, presenting.
- **What's knowable now:** the heart attack target is defined today. The diabetes target arrives Thursday.
- **Real versus synthetic data:** real data may carry more weight and is likely to be messier. Synthetic data may be tidier but may lack real-world quirks. The same HDN rules apply to both.
- **Difficulty:** on the orientation call, Amol said the two challenges were set up to be roughly similar in difficulty, each with its own wrinkles.
- **Risk of the outputs:**
  - Suggesting a test and suggesting a dose need different safeguards.
  - Health Canada's guidance keeps software outside device rules only if it supports, rather than replaces, clinical judgement, and if clinicians can independently review the basis for its recommendations.
- **Story clarity** for a mixed audience of clinicians, officials, and AI people.
- **What each track lets us show** with Cohere's tools and with ML. Both tracks allow extraction, tool use, retrieval with citations, and multi-step workflows.

## 4. Product directions

### Ways a product can vary (mix and match)

- **User:** physician, nurse (including triage, charge, and night nurses), pharmacist, diabetes or specialist team, patient or family, quality or ward manager, hospital leaders.
- **Moment:** arrival, the first hours, the admission medicine review, morning rounds, handoff, overnight, discharge, after the fact (audit), before launch (setting thresholds).
- **Automation level:** ask for missing facts, inform, recommend, draft an order or note, act after sign-off, act automatically.
- **Agency:**
  - a fixed pipeline
  - the model choosing some steps (what to retrieve, what to ask)
  - the model planning several steps
  - several models checking each other
- **Interface:** dashboard, worklist, a card inside the note or order view, form, chat, voice, handoff sheet, text message.
- **Scope:** one patient, a ward, the hospital, a network of hospitals.
- **Error direction:** catch more cases, or safely rule out and avoid unneeded tests.
- **Setting:** a large academic hospital, a smaller hospital without a cath lab, or a hub that supports several hospitals.

### What the evidence says

Each option was checked against the same standard for both tracks. Grades and sources are in [direction-evidence.md](direction-evidence.md).

- **Detection alone isn't enough.** A more sensitive troponin test found more heart injury, but didn't reduce MI or cardiovascular death at one year (High-STEACS, 48,282 patients). The tools with outcome evidence pair a flag with a next step.
- **Recommendations at the point of decision work best.**
  - Decision support improved practice in 30 of 32 systems that were automatic, in the workflow, timely, and recommended an action (review, 2005).
  - On average, decision support raises adherence by about 6 points (meta-analysis, 2020).
- **A named responder with a set response.**
  - CHARTwatch is the early-warning system on St. Michael's general medicine unit. It paged physicians and charge nurses, and high-risk alerts started a set response.
  - It was linked to fewer non-palliative deaths (2.1% to 1.6%), though not significantly against control units (nonrandomized, 2016 to 2022).
  - Its first author, Amol Verma, spoke on the orientation call.
- **Heart's best outcome evidence:** in a 15,965-patient randomized trial, AI-ECG alerts to physicians cut 90-day deaths from 4.3% to 3.6%. That model predicted death risk, not MI.
- **Diabetes' best-documented problem comes during the stay.**
  - In England's 2019 national audit, two in five insulin-treated inpatients' charts had an insulin error, and 7% of inpatients with diabetes had a severe low within a week. No Canadian or Indian equivalent was found.
  - Proactive specialist review cut adverse glucose days by 24% (randomized).
  - Remote glucose advice was followed by 39% fewer high and 36% fewer low patient-days (observational).
- **Sign-off is easy to rubber-stamp.** Physicians accepted 752 of 760 AI insulin recommendations in one trial. In a systematic review, wrong advice raised the risk of error (RR 1.26).
- **Agent design:**
  - Every tool with outcome evidence ran a fixed pipeline.
  - Older open models diagnosed less accurately when they had to gather information themselves (46 to 55%) than when given everything (59 to 68%).
  - Evidence on models checking each other is mixed.
  - In benchmarks, calculations were most reliable when the model did one narrow job, such as extracting inputs or choosing a tool, and code did the arithmetic. Citations needed a separate check of each claim against its source. Patterns and sources are in [agent-design-evidence.md](agent-design-evidence.md).
- **Time versus resources:** for clinical impact, the evidence is firmer for resource use, such as admissions, length of stay, and time in the ED, than for minutes saved. A single alert takes seconds, so time savings add up only with volume, and health IT has often added documentation time. Details are in [direction-evidence.md](direction-evidence.md) section 10.
- **Alert burden:** clinicians override 46 to 96% of alerts. Deployed systems set their thresholds against staff workload.
- **Chat isn't a shortcut.** In randomized trials, GPT-4 didn't improve physicians' diagnostic reasoning. People using LLMs identified relevant conditions in under 34.5% of cases, though the LLMs alone did far better.

### Directions with evidence behind them

Each combines options from the lists above. None is decided.

**Strongest combined evidence:** a large, documented problem, evidence that acting helps, data that supports it, and a real role for AI.

| Direction | Track | Why | Main risk |
|---|---|---|---|
| Ward glucose worklist: patients at risk of lows or highs, or whose situation changed and whose plan didn't, with drafted, cited advice for a diabetes specialist, pharmacist, or physician to sign | Diabetes | Insulin errors and lows are common (England). Proactive and remote specialist review helped (one RCT, plus observational studies) | No doses or weight in the data. Rubber-stamping. Order sets that cut lows raised highs |
| First-hours flag with its reasons, the next test that would most change the estimate, and a named responder | Heart | The defined label fits. AI-ECG alerts cut deaths (RCT). A set response pathway on the same ward (CHARTwatch) | Detection alone didn't help (High-STEACS). Alert burden |

**Promising, with specific gaps**

| Direction | Track | Why | Gap or risk |
|---|---|---|---|
| Admission glucose check and first plan, including a review of home medicines | Diabetes | A third of screened inpatients had high glucose (review). Proactive care within 24 hours helped (RCT). Medication-history errors are common at admission | Basal-bolus brought more severe lows (low-certainty review). Home medicines must come from the note |
| Troponin stewardship: safe rule-out and fewer unneeded tests | Heart | 79% of raised troponins in 14 Texas hospitals came from visits with another main diagnosis. Early rule-out shortened emergency stays without more MI or cardiac death at one year | A missed MI. Depends on whether the label counts type 2 MI |
| Feedback to a ward or hospital, with drafted action plans | Both; diabetes data fits best | Audit and feedback improves practice by a median 2.7 points (292 studies), more with individual data, peer comparison, and action plans | Hospital-level report cards changed processes more than outcomes. The data probably doesn't identify clinicians |
| Handoff and escalation packet: the model's risk, pending items, and if-then plans | Both | A structured handoff programme cut medical errors 23% and preventable adverse events 30% (paediatric residency programmes) | LLM-written handoff notes were rated slightly less safe than physicians' (4.06 vs 4.50 out of 5). If an LLM writes the packet, a citation for every line is one safeguard |
| Threshold and workload simulator: alerts per day, catches, and misses at each threshold | Both | Alert fatigue is well documented. Deployed systems chose thresholds against workload | Summary curves would need to leave HDN (ask the organizers). It can also be a panel inside any direction |

**Depend on the data or less tested**

| Direction | Track | Why | Gap or risk |
|---|---|---|---|
| Atypical-presentation and equity check: non-chest-pain warning signs, and follow-through by sex, age, income, and hospital | Heart | A third of MIs come without chest pain (older US data). Sex gaps in treatment in Delhi and Ontario | Works only if the synthetic data contains these patterns. A sex-specific threshold alone didn't close gaps |
| Discharge safety check for intensified diabetes drugs, with follow-up and plain-language instructions | Diabetes | Intensifying at discharge was linked to about twice the 30-day severe lows (older US veterans) | Limited evidence. Discharge medicines may not be in the data |
| Transfer support for hospitals without a cath lab | Heart | India's STEMI guideline sets five facility levels. 36% of Canadians aged 40 and over lived more than an hour from a PCI hospital (2006) | MIs on a GIM ward are rarely STEMI. A Kerala quality programme didn't cut events |
| Risk explanation or decision aid in the patient's language, signed off by a clinician | Both | A chest-pain decision aid cut observation admissions from 52% to 37% (RCT). Patients who speak neither official language have 30% more harmful events (CIHI) | Translation error rates vary widely by language, and no Indian-language evidence was found |

**Weaker evidence as a core feature:**
- several models checking each other
- free-form chat
- overnight lists for diabetes, since the GIM data has no clock time
- voice input, since Cohere Transcribe has no Indian languages

### How the directions meet the rubric

The last three columns describe how each direction could engage the rubric's criteria. They're options for the team to weigh, not predicted scores [Option]. Within a track, the prediction task is the same for every direction.

| Direction | Clinical-impact channels | Cohere features it would use | A possible agentic step |
|---|---|---|---|
| Ward glucose worklist with drafted, cited advice | Fewer lows and highs, plus specialist and pharmacist time | Extraction, tool calls to the model, retrieval with citations, drafting | Gather missing facts (intake, steroids, weight) before drafting, then check the draft against retrieved rules |
| First-hours flag with reasons, next test, and named responder | Earlier diagnosis and targeted testing | Extraction including negation, tool calls, retrieval with citations | Pick the next test that most changes the estimate, by running what-ifs through the model |
| Admission glucose check and first plan | Fewer lows and highs, plus the admitting team's time | Extraction of home medicines, retrieval, drafting | Ask for missing facts, and check home medicines against hold rules |
| Troponin stewardship | Fewer unneeded tests and shorter stays | Extraction, tool calls, retrieval with citations | Weigh other causes found in the note before suggesting a safe rule-out |
| Feedback with drafted action plans | Ward-level care quality and the quality team's time | Drafting, retrieval of guideline targets | Choose which changes to explain, and draft an action plan from the guidelines |
| Handoff and escalation packet | Handoff errors and clinicians' time | Summaries with citations, structured output, tool calls | Decide which pending items need if-then plans, and rerun the risk when values change |
| Threshold and workload simulator | Alert load and staff time | Tool calls, plain-language explanations | Answer what-if questions by calling the model at different thresholds |
| Atypical-presentation and equity check | Missed MIs and equity | Extraction including negation, structured output | Audit the flags by subgroup and explain the gaps |
| Discharge safety check | Lows after discharge | Extraction, drafting, translation | Check discharge drugs against rules before drafting instructions |
| Transfer support | Time to treatment in smaller hospitals | Retrieval of level-matched guidance, translation | Ask about the site's capability, then retrieve the matching pathway |
| Patient-language explanation or decision aid | Shared decisions and equity | Translation, retrieval with citations, plain-language drafting | Adapt the explanation to the patient's questions |

**Opening the pitch:** facts with their sources, sorted by track, are in the fact bank in [direction-evidence.md](direction-evidence.md).

## 5. Where Cohere's tools could fit

The handbook's evaluation focus describes good use of Cohere as cohesive use of its models and features, beyond a basic chat wrapper. It names tool use, grounded retrieval with citations, structured outputs, and agentic workflows. The rubric arrived later, on Dec 9 ([judging-rubric.md](../official/judging-rubric.md)). One approach is to use a Cohere tool where it's as good as or better than the alternatives, and not to add one just to tick a box. Details of the public benchmarks are in [cohere-model-benchmarks.md](cohere-model-benchmarks.md).

- **The rubric** gives a 5 for a "cohesive multi-feature design" with "useful agentic processes", and a 1 for a "basic chat interface with shaky outputs" [Rubric].
- **Grace's Dec 9 tests, run by Claude Code,** found extraction faithful but variable between runs. They also found the model gives clinical specifics without refusing. For an app that extracts values from notes, gives doses, or applies guideline rules, the tests doc points to checks in code: validated fields, quotes checked against the note, and rules and doses computed in code. Of these, only the quote check was run (none of 174 quotes failed). Converting units in code was also tested (14 of 14 right, the same as asking the model). The details are in [cohere-api-tests.md](cohere-api-tests.md) [Tested].

| Need | Cohere option (handbook) | Public evidence | Alternatives to weigh |
|---|---|---|---|
| Pull facts from a note | Chat with structured outputs (JSON schema) | Command A+ does well on an independent tool-use benchmark and has a low hallucination rate. It ranks near the bottom on two independent clinical benchmarks, note writing and ICD-10 coding | Rules or keywords for simple fields |
| Call our model | Tool calling | The same tool-use benchmark. No function-calling leaderboard entry yet | Plain function calls in code |
| Find guideline passages | Embed and Rerank | Embed v5 ranked 3rd of 241 on a medical retrieval set, in our ranking of public MTEB results. Rerank v5 has vendor benchmarks only | Keyword search, local embeddings |
| Cite sources | Chat with documents (native citations) | No citation benchmark found | Manual source linking |
| Read guideline PDFs | Parse | Vendor benchmarks only: slightly below frontier models, at much lower cost | pypdf and similar libraries |
| Translate patient text | north-small-translate-1.0 (an experimental version for the event) | Strong vendor-reported scores, mid-table in an independent human evaluation. No Indian-language test found | Other translation services. Check quality either way |
| Voice input | Transcribe | Accurate in English, though newer models have since overtaken it. No Indian languages and no speaker labels | Other speech-to-text tools |
| Coding help | North Code (accounts to come) | Not reviewed | Claude Code and other assistants are allowed |

## 6. Open questions for the team

1. Which track?
2. Which user and moment are we designing for, and who acts on the output?
3. How much automation, and how agentic should it be?
4. Which error direction matters more to the clinicians we'd design for: catching more cases, or safely ruling out?
5. Who owns Stage 1, Stage 2, the interface, the pitch, and the shared feature list between the stages?
6. Which tools: a shared repo, Claude Code, North Code, collaborative Jupyter in HDN?
7. What's each track's benchmark, which metric scores it, and will teams see their test-set score before demos? (Ask at kickoff.)
8. What would make us change direction after Thursday's 3:30 challenge briefing?
