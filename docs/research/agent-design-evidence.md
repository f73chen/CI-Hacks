# Agent Design and Reliability Evidence

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement may change what applies.

**Read section 1 first (about 3 minutes). The rest is reference.**

Evidence on how to make the Stage 2 app's AI steps reliable, and agentic where that helps, whatever product the team builds. The rubric's top score for Use of Cohere is a "cohesive multi-feature design" with "useful agentic processes". Its lowest is a "basic chat interface with shaky outputs" [Rubric]. This doc doesn't pick a design. Evidence on how much autonomy to give the app, and on regulation, is in [direction-evidence.md](direction-evidence.md) section 4.

---

## How to read this

- **Labels**, as in the repo's [AGENTS.md](../../AGENTS.md), which uses [Research] for both strengths:
  - **[Rubric], [Docs]:** confirmed by the organizers' rubric or Cohere's documentation.
  - **[Tested]:** Grace's Dec 9 Cohere tests, run by Claude Code ([cohere-api-tests.md](cohere-api-tests.md)).
  - **[Research: strong]:** a meta-analysis, official guideline, or several large consistent studies.
  - **[Research: moderate]:** one large study, or several smaller consistent ones.
  - **[Option]:** weaker or mixed evidence, or reasoning alone. Listed as unranked choices.
- **"Fits"** says which designs a pattern applies to. "Any" means any product direction.
- **Limits:**
  - Most of the evidence comes from benchmarks and simulations, not patient outcomes, and many sources are preprints.
  - Most results used GPT-4-era models. Few used Cohere models, among them Grace's Dec 9 tests and Cohere's own report on Command A.
  - None of it comes from Canada or India. Canadian evaluations exist but aren't covered here. For example, retrieval raised GPT-4o's adherence to Canadian radiology guidelines from 81.7% to 97.2% (Dietrich, Can Assoc Radiol J 2025, abstract), and ChatGPT's triage scores varied across 30 repeats on the Canadian triage scale (Franc, CJEM 2024, abstract).

## 1. Summary

| Pattern | Label | Fits | Evidence in one line |
|---|---|---|---|
| Compute scores, doses, and unit conversions in code. If a model extracts the inputs, it can call the tool, or code can run the tool on the extracted values. If the app shows the result, it can show the inputs beside it | [Research: moderate], [Tested] | Any step with a calculation | Tools cut wrong answers sharply. Most remaining errors came from extraction, and in one preprint the LLM-written tools caused the rest |
| Answer from retrieved guideline passages, with citations | [Research: strong], [Tested] | Any step that cites guidance | Pooled across 20 studies, retrieval raised the odds of better performance (OR 1.35), with signs of small-study bias |
| Check that each citation supports its claim and is about the same drug or condition | [Research: moderate], [Tested] | Any step that cites guidance | 50 to 90% of cited answers weren't fully supported by their sources |
| Normalize values with lookup tables or fixed lists, not by generating them | [Research: moderate], [Tested] | Any | GPT-4 matched only 33.9% of diagnosis codes exactly |
| If the app escalates cases, trigger escalation with rules in code, not the model's stated confidence | [Research: moderate]. The triggers are [Option] | Any | Stated confidence was 76.1% when right and 74.4% when wrong |
| Check with code, rules, or sources rather than asking the model to critique itself | [Research: moderate], not clinical | Any | Unaided self-correction made GPT-4 worse at maths |
| Test multi-step agents several times per case, and check the actions they took | [Research: moderate] | Agentic steps | gpt-4o solved 61.2% of retail tasks on one try but under 25% on all eight (not clinical) |
| Ask for missing information only when it could change the result, decided in code | [Research: moderate] that leaving it to the model underperforms. The code check is [Option] | Interactive designs | Given the option, models asked no questions in most cases. The best strategy recovered under half the gap on MedQA cases, but about 70% for GPT-4 on CRAFT-MD cases |
| Quote and prune: require a supporting quote for each extracted item, and drop items without one | [Option], [Tested] | Extraction | Full self-checking, which also looks for missed items, raised F1 on 5 of 5 tasks. Quote and prune alone was tested on 2 tasks, with gains under 0.02 F1, and there the model judged each quote. All 174 quotes were real in Grace's Dec 9 tests |
| Convert guideline tables to text before indexing them or putting them in the prompt | [Option] | Any step that gives the model guideline tables | Table questions rose from 60% to 96% on one guideline once tables were rewritten as text and the text restructured (5 questions) |
| In JSON schemas, put reasoning before answer fields and keep schemas simple | [Option], mixed | Structured output | A schema forced through the prompt hurt one model's maths reasoning, and JSON mode did worst on reasoning for most models. JSON mode helped one model on a classification task |
| Rerun and flag disagreements rather than relying on temperature 0 | [Option], [Tested] | Any | Temperature had no significant effect on accuracy, and temperature 0 looped in Grace's Dec 9 tests |
| Sign-off that names what the clinician should check | [Option] | Designs with a human checkpoint | Deliberately wrong AI advice lowered trained physicians' scores by 14 points |
| If the app takes "why" and "what if" questions, answer them by running the Stage 1 model, with the LLM explaining the computed result | [Option], mixed | Designs that show the prediction | Health workers answered more questions correctly with a conversational interface to the model than with a dashboard |
| Learn when to defer a prediction to clinicians | [Research: moderate], one study | Designs that flag cases | Cut false positives by 25% and workload by 66% in a simulation of UK breast screening. Pending the HDN data check: it trains on a clinician's read and the true outcome for every case |

**Pattern across the evidence:** calculations were most reliable when the model did one narrow job, such as extracting inputs or choosing a tool, and code did the arithmetic. Citations needed a separate check of each claim against its source. The checker that matched doctors was a second model, not code. Evidence on longer chains is mixed. Success on every one of several repeated runs was much lower than success on one run. This doesn't settle how agentic the app should be. That stays a team decision.

## 2. Tool use: compute in code

- **[Research: moderate] LLMs alone get clinical calculations wrong often.** On 1,047 cases from 55 medical calculators, GPT-4's best score was 50.91% without tools (MedCalc-Bench, NeurIPS 2024).
- **Tools help a lot:**
  - With task-specific tools, wrong answers fell from 64% to 4.8% for GPT-based models, and from 88% to 16% for LLaMa-based models (Goodell, npj Digital Medicine 2025).
  - In the same study, a general code interpreter raised GPT-4o's accuracy only from 36% to 46%. Task-specific tools reached 95%, against 82% for a code interpreter plus retrieval (Goodell, npj Digital Medicine 2025).
  - A library of 2,164 calculators raised GPT-4 from 40.9% to 87.7% on 350 risk questions. Physicians reviewed 80 patient-calculator pairs from real emergency notes, the 5 highest-risk patients for each of 16 calculators. In 10.6% the calculator didn't fit the patient. Where it fit or partly fit, the calculation was correct in 52.3% and partly correct in 28.5% (AgentMD, Nature Communications 2025).
- **The catch is extraction.** In a 2026 preprint, a tool pipeline scored 86.73%, against 69.46% when the same fine-tuned model answered without the tool. 80 of its 146 remaining errors came from extracting inputs. One example missed that a statin implies high cholesterol in a HEART score. The other 66 came from the LLM-written tools, including their rounding, unit, and date rules. One tool read hydrocortisone as cortisone. AgentMD's HEART-score errors came from wrong assumptions about missing values.
- **[Tested]:** in Grace's Dec 9 tests, the model invented doses when asked directly.

## 3. Retrieval and citations

- **[Research: strong] Retrieval helps, modestly.** A meta-analysis of 20 studies found a pooled odds ratio of 1.35 (95% CI 1.19 to 1.53) for better performance with retrieval. Its funnel-plot test suggested small-study bias (Liu, JAMIA 2025).
- **[Tested]:** on 4 questions with one run each, the top 3 reranked passages beat sending the whole chapter, and were about twice as fast. In the practice run, rerank once dropped the passage that answered a question most directly.
- **[Research: moderate] Citations need checking.**
  - Across 800 questions and 7 models, 50 to 90% of responses weren't fully supported by the sources they cited. An automated checker agreed with doctors' consensus 88.7% of the time, about as often as doctors agreed with each other, 86.1% (Wu, Nature Communications 2025).
  - In a deployed clinical retrieval system, 7.8% of answers about 740 drug-disease pairs cited real evidence about a different drug. In a 200-case human review, a check that the cited evidence applies to the queried drug caught 96.3% of these and 72.8% of all failures, at 90.4% precision (NeurIPS 2026 poster, abstract). The abstract doesn't say how the check worked.
- **[Option] Tables:** on one hepatitis C guideline, table questions scored 28% with no guideline, 60% with the guideline's tables pasted in as .csv, and 96% once the tables were rewritten as text lists and the text given a consistent structure. That came from 5 questions asked 5 times each, with the guideline text given in the prompt (Kresevic, npj Digital Medicine 2024).

## 4. Asking for missing information

- **[Research: moderate] Leaving it to the model underperforms.**
  - In MediQ's basic setup, models could ask but asked no questions in most cases. On MedQA cases GPT-4 scored 79.7% with full information, 54.5% with partial information, and 66.1% with the best asking strategy, recovering under half the gap. On CRAFT-MD cases its best strategy recovered about 70% of the gap (NeurIPS 2024).
  - In CRAFT-MD, GPT-4's multiple-choice diagnostic accuracy fell from 0.820 with the full case to 0.627 when it had to take the history in conversation (Nature Medicine 2025).
- **[Option] A check in code:** for a score with a threshold, code can compute the lowest and highest possible total score given the missing inputs. If both land on the same side of the threshold, the missing inputs don't matter. In a 2026 preprint built on 15 clinical scores, models without extended reasoning picked the wrong case 34 to 43% of the time in a two-choice test. With the most reasoning, errors fell to 2 to 20%, but adding an input still pulled models toward calling a case decidable when it wasn't.

## 5. Checking and escalating

- **[Research: moderate], not clinical: self-critique isn't a check.** Without outside feedback, two rounds of self-correction lowered GPT-4's maths accuracy from 95.5% to 89.0%. Debate among three copies of GPT-3.5 also trailed majority voting over the same number of answers (Huang, ICLR 2024).
- **[Option] A second-model verifier needs its own audit.** On four European cardiology guidelines, only 44.7 to 50.6% of a verifier's flags were true errors. Corrections triggered by its flags introduced 35% of the errors left in final answers. Even so, the whole pipeline cut hallucinated content about tenfold, leaving genuine errors in 1.7% of answers (preprint 2026).
- **[Option] Rule checks on doses:** no randomized trial of rule checkers on LLM output was found. One online pharmacy put deterministic pharmacy rule checks on an LLM's medication directions. In a before-and-after study the whole system cut near-miss events by 33% against the pharmacy's previous system, but the rules' own effect wasn't isolated (MEDIC, Nature Medicine 2024, Amazon authors). Across 91 prescribing-error scenarios, the best LLM alone found 51% of errors. Retrieval helped the other four models but not the best one, which scored 49% with it (Ong, Cell Reports Medicine 2025).
- **[Research: moderate] Stated confidence barely separates right from wrong.** Across 12 LLMs and 1,965 multiple-choice questions, average confidence was 76.1% on right answers and 74.4% on wrong ones. Per model, the gap was 0.6 to 5.4 points (Omar, JMIR Medical Informatics 2025).
- **[Option] Rule-based triggers:** if the app escalates, examples are a missing input that could change the answer, empty retrieval, a broken rule, or a Stage 1 risk near the threshold.
- **[Option] Sign-off alone doesn't protect.** In a trial with 44 physicians who'd had 20 hours of AI training, the 22 given GPT-4o suggestions with deliberate errors in 3 of 6 cases scored 14.0 points lower on diagnostic reasoning than the 22 given error-free ones (NEJM AI 2026, abstract). Pharmacists working with an LLM caught 66% of serious-harm errors, against 52% for the LLM alone. Only six pharmacists took part, and overall accuracy didn't differ significantly between modes (Ong 2025).
- **[Research: moderate], one study: learned deferral.** In a retrospective simulation of UK breast screening, a system that learned when to pass a model's call to clinicians cut false positives by 25% and clinician workload by 66%, with no more missed cancers (CoDoC, Nature Medicine 2023, abstract, by Google authors). Pending the HDN data check: it trains on a clinician's read and the true outcome for every case, so it fits only if the data has both.

## 6. Structured output

- **[Option], mixed: JSON schemas.**
  - Forcing a schema through the prompt cut one model's maths-reasoning accuracy from 86.51 to 23.44, partly because most of those outputs couldn't be parsed. Asking for JSON without a schema didn't hurt that model (86.99), but cut LLaMA-3-8B from 75.13 to 64.67. JSON mode did worst on reasoning tasks for most models, though a newer schema-enforcing API came close to free text on one model. On a diagnosis classification task, JSON mode raised Gemini 1.5 Flash's accuracy. Reasoning in free text first, then formatting, matched free text (Tam, EMNLP Industry 2024).
  - For clinical notes, prompt changes within a JSON function-call setup cut major omissions from 61 to 0, while adding a step that first pulled atomic facts out of the transcript raised major hallucinations from 4 to 25, in 25 notes per experiment (Asgari, npj Digital Medicine 2025, all authors worked for a scribe company).
- **[Research: moderate] Normalize by lookup.** GPT-4 matched only 33.9% of 15,950 ICD-10-CM codes exactly, and 18.5% of its wrong codes didn't exist (Soroush, NEJM AI 2024). **[Tested]:** sex came back in five spellings across runs.
- **[Option] Temperature and repeats.** Temperatures from 0 to 1.0 had no significant effect on accuracy (Renze, EMNLP Findings 2024, abstract). **[Tested]:** temperature 0 looped in 4 of 8 runs, and calls took 12 to 31 seconds, so repeated runs cost time unless they run in parallel.

## 7. Agent reliability

- **[Research: moderate] Test agents more than once.**
  - In τ-bench, gpt-4o solved 61.2% of retail tasks on one try, but fewer than 25% on all of eight tries. Most failures were wrong arguments or information (55%) or wrong decisions (25%) (ICLR 2025, not clinical).
  - Cohere's own report gives τ-bench results across repeated runs for Command A, an older model than the handbook's Command A+. It solved 60.0% of retail tasks on one run and 40.4% on all four (vendor-reported, not clinical).
  - In PhysicianBench, tasks took about 27 tool calls. The best model passed 46.3% of tasks once and 28.0% on all three runs. Clinical reasoning caused the largest share of its failures. Its most common action failure was writing an order into the note without placing it (preprint 2026).
- **What it could mean [Option]:** if the app has agentic steps, run each demo case several times before the Friday demos, and check the actions taken as well as the final text.

## 8. The Stage 1 model and the LLM

- **[Option], mixed: explaining a prediction.**
  - With TalkToModel, a conversational interface that runs the model to answer questions, 45 health workers got 91.8% of the questions they answered right, against 66.1% with a dashboard. They also answered more of the questions (86.2% against 74.7%). The parser TalkToModel used matched the correct parse exactly for 63.5 to 76.8% of test questions (Nature Machine Intelligence 2023).
  - Explanations a small local LLM (Llama 3.2 3B) wrote from patient data and the predicted risk overlapped little with an ICU model's top three SHAP drivers, in 14 cases. A four-step agent pipeline overlapped even less, though it cited guidelines more (preprint 2026).
  - A review of 10 studies found explanations can raise or lower clinicians' trust. In one included study, they didn't help clinicians spot wrong advice (Rosenbacke, JMIR AI 2024).
- **[Tested]:** a value in the wrong unit silently flipped the model's answer, so units need checking before the model is called.

## Where Cohere fits

Each pattern can use one of the features tried in Grace's Dec 9 tests [Tested]:
- **Tool use and structured output:** Chat with tools or a JSON schema.
- **Retrieval and citations:** Embed, then Rerank, then Chat with documents, which returns citations.
- **Everything else, including calculations, lookups, rule checks, and escalation triggers:** plain code.

## Looked for and not found

- A randomized trial of rule checkers on LLM medication output
- Studies where clinicians, rather than simulated patients, answer the model's questions
- Independent or clinical repeated-run reliability (pass^k) for Cohere models, and any for Command A+
- A randomized trial of an LLM explaining a clinical ML prediction

## Sources

"Abstract" means only the abstract was read. "Preprint" means not peer reviewed.

- MedCalc-Bench 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC12478433/
- Goodell 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC11914283/
- AgentMD 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC12549800
- Tool-pipeline extraction errors (preprint 2026): https://arxiv.org/pdf/2610.21477
- Liu 2025: https://academic.oup.com/jamia/article/32/4/605/7954485
- Wu 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC12003634/
- Wrong-entity citations (NeurIPS 2026 poster, abstract): https://neurips.cc/virtual/2026/poster/152927
- Kresevic 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11039454
- MediQ 2024: https://arxiv.org/pdf/2406.00922v3
- CRAFT-MD 2025: https://gwern.net/doc/ai/nn/transformer/gpt/4/nonfiction/2025-johri.pdf
- Missing-input check (preprint 2026): https://arxiv.org/pdf/2610.25819
- Huang 2024: https://arxiv.org/html/2310.01798v2
- Verifier audit (preprint 2026): https://arxiv.org/pdf/2611.34427
- Gero 2023 (preprint): https://arxiv.org/pdf/2306.00024
- MEDIC 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11186789/
- Ong 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC12629785
- Omar 2025: https://medinform.jmir.org/2025/1/e66917/PDF
- Physician trial with wrong AI advice (NEJM AI 2026, abstract): https://doi.org/10.1056/AIoa2501001
- CoDoC 2023 (abstract): https://www.nature.com/articles/s41591-023-02437-x.pdf
- Tam 2024: https://aclanthology.org/2024.emnlp-industry.91.pdf
- Asgari 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC12075489/
- Soroush 2024: https://doi.org/10.1056/AIdbp2300040
- Renze 2024 (abstract): https://aclanthology.org/2024.findings-emnlp.432
- τ-bench 2025: https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf
- Command A report (Cohere 2025): https://arxiv.org/pdf/2504.00698v2
- PhysicianBench (preprint 2026): https://arxiv.org/pdf/2605.02240
- TalkToModel 2023: https://arxiv.org/pdf/2207.04154
- LLM explanations of an ICU model (preprint 2026): https://arxiv.org/pdf/2608.26109
- Rosenbacke 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11561425/
- Dietrich 2025 (abstract): https://doi.org/10.1177/08465371251323124
- Franc 2024 (abstract): https://doi.org/10.1007/s43678-023-00616-w
