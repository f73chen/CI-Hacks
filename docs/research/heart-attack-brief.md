# Heart Attack Track: Research Brief

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement and rubric may change what applies.

**Read sections 1 and 2 first (about 5 minutes). The rest is reference.**

Background on the task, the clinical basics, the published evidence, and what to check in the data. It doesn't recommend a product or a modelling approach. Product ideas for both tracks are in [track-comparison.md](track-comparison.md). Most numbers below come from populations unlike this dataset, so each carries its setting and year. This isn't clinical guidance.

---

## 1. The task as given

**Official challenge statement:** "Design an AI system that identifies early warning signals of heart attacks based on patient data and facilitates early investigation and treatment."

**Prediction task** (from the GEMINI data overview, which this repo has [in part](../official/gemini-data-overview.md)): identify encounters where an acute myocardial infarction (MI) was present at presentation, using information available during the first six hours.

- **Data:** synthetic general internal medicine (GIM) encounters, with patients presenting for a range of concerns. The overview says the data is simulated and not meant for real-world clinical use.
- **Label:** `1` if acute MI was present at presentation, `0` otherwise. The overview says only that the label isn't defined by a single test result.
- **Size:** 9,000 train and 3,000 validation encounters with labels. The organizers hold the labels for 3,000 test encounters. Scoring and submission instructions come with the challenge prompt.
- **Tables:**

| Table | Contents | Time column |
|---|---|---|
| encounters | hospital (1 to 5), age, sex, income quintile | `presentation_time`, the start of the six-hour window |
| comorbidities | pre-existing conditions | none |
| labs | test name, value, unit | `collection_time` and `result_available_time` |
| vitals | type, value, unit | `measurement_time` |
| imaging | orders only (type of imaging), no results | `order_time` |
| ecg | at most one row per encounter: rhythm, ST segment, T wave, Q wave, affected region, conduction abnormality | `performed_date_time` |
| admission_reasons | reasons recorded for presenting (row order isn't priority) | none |
| presenting_complaint | one free-text admission note per encounter | none |

- **Missing data:** the overview says an absent record doesn't necessarily mean a normal result or an absent symptom.
- **From the handbook:**
  - Stage 1 is judged on soundness and performance against the track benchmark, with data leakage and calibration named as pitfalls. The rubric came out on Dec 9 ([judging-rubric.md](../official/judging-rubric.md)). It scores the prediction task against the organizers' benchmark, with data leakage as its example of a major flaw.
  - Stage 2 demos use standardized synthetic admission notes, the same for every team.
  - Recommended Canadian guideline chapters come with the prompt. The handbook's example web search includes ccs.ca (Canadian Cardiovascular Society).

## 2. Key points

1. **An MI needs two things:** acute heart muscle injury, shown by troponin, and evidence of ischemia. A raised troponin alone isn't an MI.
2. **Many patients with raised troponin don't have a type 1 MI** (the kind caused by a clot in a coronary artery). At one Scottish hospital in 2008 and 2009, of 2,122 patients with raised troponin, 20% had a type 2 MI (from an oxygen supply-demand mismatch) and 25% had injury without MI. Whether the hackathon label counts type 2 MI is unknown.
3. **MI often comes without chest pain.** In a US registry from 1994 to 1998, 33% of MI patients had no chest pain on arrival, and their in-hospital mortality was higher. In a larger US registry (1994 to 2006), 42% of women and 31% of men had no chest pain.
4. **Published models score high on a different problem.** CoDE-ACS and MI3 report AUROCs of about 0.95 to 0.96 in emergency patients with suspected heart attack, mostly predicting type 1 MI from real troponin results. This dataset's population, label, and data are different, so those numbers aren't a direct target.
5. **Timing details matter.** Labs have two times (collected and resulted). The ECG may be missing or done after hour 6. Imaging rows record clinicians' orders. Three tables have no timestamp.
6. **Units and hospitals.** Lab rows carry units, and there are five hospitals. In practice, troponin cut-offs depend on the test and on sex. Whether this synthetic data varies tests or units by hospital is something to check.
7. **There's no ethnicity field.** The international figures in section 7 describe the problem, not anything the model can show.

## 3. Clinical background

### What counts as an MI (Fourth Universal Definition, 2018)

- **Myocardial injury:** a troponin value above the 99th percentile upper reference limit (URL). It's acute if values rise or fall, and chronic if they're stable.
- **MI:** acute myocardial injury plus clinical evidence of ischemia. Evidence includes symptoms, new ischemic ECG changes, new pathological Q waves, and new imaging evidence of lost heart muscle. For type 1 MI, a coronary clot found on angiography or autopsy also counts.
- **Type 1 MI:** plaque rupture or erosion with a clot in a coronary artery.
- **Type 2 MI:** an imbalance between oxygen supply and demand. Causes include another illness (such as anemia, a fast heart rhythm, low blood pressure, or low oxygen), coronary spasm, embolism, and dissection.
- **Non-ischemic myocardial injury:** raised troponin without evidence of ischemia. Causes include kidney disease, sepsis, heart failure, pulmonary embolism, and myocarditis.

### How MI is diagnosed

- An ECG is done early. ST-elevation MI (STEMI) leads to immediate treatment to reopen the artery. Otherwise, high-sensitivity troponin pathways guide the decision.
- **ESC 2023 guideline (European):**
  - The 0h/1h troponin algorithm is preferred, and 0h/2h is the second-best option.
  - Patients are sorted into rule-out, observe, and rule-in zones, using cut-offs specific to each troponin test.
  - Patients in the observe zone get a third sample at 3 hours.
  - A single very low result rules out MI only if symptoms started more than 3 hours earlier.
- **Canadian guidance:**
  - The handbook says recommended Canadian chapters will come with the prompt.
  - This research didn't find a Canadian Cardiovascular Society (CCS) guideline dedicated to troponin pathways.
  - A review published by the CCS (2017) summarises high-sensitivity troponin use. A single very low result on arrival lets about 20% of patients be discharged after one test, and serial testing over 1 to 2 hours discharges another 30 to 40%. A result above 5 times the upper reference limit, or a rapid rise, rules in MI with high specificity. About a third of patients stay in an observation zone even after serial testing.
  - Canadian hospitals also publish local pathways, such as Alberta Health Services' 2-hour hs-cTnT pathway.
- A rise or fall between samples shows the injury is acute. On its own, it doesn't separate MI from acute non-ischemic injury.
- ECG signs of ischemia are harder to read with left bundle branch block or a paced rhythm. The ECG table has a `conduction_abnormality` field.

### Troponin tests, units, and cut-offs

- High-sensitivity tests report in ng/L. Older tests often report in µg/L. 1 µg/L = 1,000 ng/L.
- Troponin T and troponin I are different tests, and their values aren't interchangeable.
- The 99th percentile cut-off depends on the test, on sex, and sometimes on the region:

| Test | Overall | Women | Men | Source |
|---|---|---|---|---|
| Roche hs-cTnT, outside the US | 14 ng/L | 9.0 ng/L | 16.8 ng/L | NICE |
| Roche hs-cTnT, US approval | 19 ng/L | 14 ng/L | 22 ng/L | FDA |
| Abbott hs-cTnI | 26.2 ng/L | 15.6 ng/L | 34.2 ng/L | NICE |

## 4. Documented problems

| Problem | Evidence | Setting and limits |
|---|---|---|
| MI without chest pain | 33% of MI patients had no chest pain on arrival. Their in-hospital mortality was 23.3%, against 9.3% for those with chest pain. They were older (average 74.2 vs 66.9 years), more often women (49% vs 38%) or had diabetes (33% vs 25%), arrived later (7.9 vs 5.3 hours), and were treated less often (Canto 2000) | US registry, 1994 to 1998, 434,877 confirmed MI patients |
| Differences by sex and age | 42.0% of women and 30.7% of men had no chest pain. Crude in-hospital mortality was 14.6% for women and 10.3% for men. Among patients without chest pain, women had higher adjusted mortality than men at younger ages and lower at older ages (Canto 2012) | US registry, 1994 to 2006, 1.14 million patients |
| Missed in the emergency department | 19 of 889 patients with acute MI (2.1%) were sent home (Pope 2000) | 10 US hospitals, 1990s, before high-sensitivity troponin |
| Type 2 MI and injury | Of 2,122 patients with raised troponin I, 20.2% had type 2 MI and 24.6% had injury without MI. Five-year mortality was 62.5% after type 2 MI and 72.4% after injury, against 36.7% after type 1 (Chapman 2018) | One hospital in Edinburgh, 2008 to 2009; troponin I of 0.05 µg/L or more |
| Type 2 MI mortality | Of 3,762 hospital patients who had troponin measured, 13% had an MI. Over a median of 2.1 years, 49% of those with type 2 MI died, against 26% with type 1 (Saaby 2014) | One hospital, over one year (the abstract doesn't give the place or dates) |
| One sepsis model did worse on external data | A widely used sepsis model had an AUROC of 0.63 on external data, against 0.76 to 0.83 reported by its developer. It alerted on 18% of hospitalizations and missed 67% of sepsis cases (Wong 2021) | Michigan Medicine, 2018 to 2019. A sepsis model, included as a general example of external validation and alert volume |

## 5. Published models and tools

| Tool | Predicts, in whom | Inputs | Reported results |
|---|---|---|---|
| CoDE-ACS (Doudesis 2023) | Type 1 MI (plus types 4b and 4c) in emergency patients with suspected acute coronary syndrome; STEMI excluded | High-sensitivity troponin I from one manufacturer, at presentation or serially, plus routine clinical details | AUROC 0.953 in 10,286 patients from seven cohorts (trained on 10,038). At presentation, it classed 61% as low probability (27% with fixed troponin cut-offs) at a similar negative predictive value, and 10% as high probability (16%) at a higher positive predictive value |
| MI3 (Than 2019) | Type 1 MI in emergency patients | Age, sex, and two high-sensitivity troponin I results with the time between them (gradient boosting) | AUC 0.963 on 7,998 patients (trained on 3,013) |
| HEART score (Six 2008) | Risk in emergency chest-pain patients | Points for history, ECG, age, risk factors, and troponin | Derived in 122 patients; built for chest pain |
| ESC 0h/1h and 0h/2h algorithms | Rule-out and rule-in of MI without ST elevation | Troponin at set times, with test-specific cut-offs | Guideline pathways |

**How comparable these are:** they were built on real emergency patients with suspected heart attack, mostly for type 1 MI, using specific troponin tests. This dataset is synthetic GIM encounters with a label whose definition isn't published. Their results show what's possible in their setting rather than a target here.

## 6. What to check in the data

| Detail | Why it matters | What to check or ask |
|---|---|---|
| Two lab times | A sample collected before hour 6 may only be resulted after it | Which time counts as available in the first six hours |
| The six-hour window | The task uses only the first six hours | Whether any rows fall after hour 6 or before `presentation_time` |
| Tables without times | Comorbidities, admission reasons, and the note have no timestamp | Whether all three describe the patient at presentation |
| ECG | At most one per encounter. Some encounters may have none, and it may be after hour 6 | How many encounters have an ECG within six hours |
| Imaging orders | They record what clinicians chose to investigate, not results | Whether to use them, since that changes what a model can claim |
| Units and hospitals | Lab and vital rows carry units, across five hospitals | Test names and units by hospital, and whether hospital alone predicts the label |
| Missing records | Absent doesn't mean normal, and who gets tested may reflect suspicion | Missingness by label and by hospital |
| Repeat measurements | The overview says repeats can show change over time | How many patients have two or more troponin results within six hours |
| Free text | The note is in the training data, and Stage 2 demos use synthetic notes | Which facts can be read reliably from a note, including negations such as "denies chest pain" |
| Label | Binary, and not defined by one test | Whether it includes type 2 MI, and the class balance |
| Synthetic data | Patterns from the literature may or may not be built in | Whether patterns such as sex differences appear before presenting them as findings |
| File formats | Keep IDs as text. The literal `NA` marks a missing income quintile. `result_available_time` is the only time column the overview doesn't describe as a UTC timestamp | Parsing settings |
| Handbook advice | Train on raw SI units (or export the scaler) so Stage 2 can pass values from a note. Avoid `class_weight="balanced"` if probabilities are shown | Which units the troponin rows use |

## 7. International perspective

**Canada**
- Heart disease was the second leading cause of death in 2023, with 57,890 deaths (Statistics Canada).
- About 63,200 adults had a first heart attack in 2012/13 (PHAC, archived 2017 fact sheet).
- Among adults who'd had a heart attack, women were about 30% more likely to die than men (age-standardized death rates, averaged over 2000/01 to 2012/13, same fact sheet).

**India and South Asia**
- In INTERHEART, the average age at first heart attack was 53.0 in five South Asian countries, against 58.8 in other countries (1,732 South Asian cases).
- At one Jaipur centre, 29.9% of 4,672 patients who had PCI (a procedure to open a blocked artery) from 2018 to 2021 had premature coronary disease.
- NORIN-STEMI followed 3,635 patients with ST-elevation MI (582 women) at two New Delhi hospitals in 2019 and 2020. Women were less likely to have angiography (62% vs 73%) and PCI (58% vs 67% in the results section; the abstract gives 62% vs 73% for PCI). One-year mortality was 22% for women and 9% for men (adjusted hazard ratio 2.1).
- WHO estimates that over three-quarters of cardiovascular deaths happen in low- and middle-income countries.

More population and policy context is in [canada-india-context-brief.md](canada-india-context-brief.md).

## 8. Open questions for mentors and organizers

**Label and data**
1. How was the label built, and does it include type 2 MI?
2. For labs, does "available in the first six hours" mean collected or resulted?
3. Are comorbidities, admission reasons, and the note all known at presentation?
4. Do test names or units differ by hospital?
5. How was the synthetic data generated, and which relationships are meant to be realistic?
6. What metric scores the test set, and what's the track benchmark?
7. Will the demo notes contain the same kinds of facts as the training data?

**Clinical**
1. On a medicine ward, which presentations of MI are most often missed?
2. What could earlier recognition change within the first six hours?
3. How do GIM teams weigh a missed MI against extra work-ups?
4. Should imaging orders count as signals?
5. How do clinicians read ST changes with bundle branch block or pacing?

## 9. Glossary

- **ACS (acute coronary syndrome):** MI or unstable angina.
- **MI (myocardial infarction):** heart muscle death from reduced blood flow. **STEMI** shows ST elevation on the ECG, and **NSTEMI** doesn't.
- **Type 1 and type 2 MI:** type 1 comes from a clot in a coronary artery, and type 2 from an oxygen supply-demand imbalance.
- **Myocardial injury:** troponin above the 99th percentile URL. Non-ischemic injury has no evidence of ischemia.
- **Troponin (cTnT, cTnI):** heart muscle proteins released on injury. **hs** means a high-sensitivity test.
- **99th percentile URL:** the cut-off above which troponin counts as raised, specific to each test.
- **ECG terms:** ST elevation or depression and T-wave inversion can signal ischemia. Q waves can signal an established infarction. Bundle branch block (LBBB, RBBB) and paced rhythms make ST changes harder to read.
- **PCI:** a catheter procedure, usually with a stent, to open a blocked artery. **Angiography:** imaging of the coronary arteries with dye.
- **GIM:** general internal medicine, the general medical ward service.
- **Model metrics:**
  - AUROC: how well a model ranks cases above non-cases.
  - AUPRC: precision against recall, useful when cases are rare.
  - Calibration: whether predicted risks match observed rates.
  - PPV and NPV: the share of positive and negative calls that are correct.

## Sources

"Abstract" means only the abstract or summary was available.

- Official: the GEMINI data overview ([partial copy](../official/gemini-data-overview.md), without most of the background) and [the Cohere handbook](../official/cohere-technical-handbook.pdf)
- Thygesen et al., Fourth Universal Definition of Myocardial Infarction, 2018: https://academic.oup.com/eurheartj/article/40/3/237/5079081
- Byrne et al., 2023 ESC Guidelines for the management of acute coronary syndromes: https://academic.oup.com/eurheartj/article/44/38/3720/7243210
- Canadian troponin sources:
  - High-sensitivity troponin review, Canadian Cardiovascular Society, 2017 (abstract): https://pubmed.ncbi.nlm.nih.gov/29407013/
  - Alberta Health Services, 2-hour hs-cTnT chest pain pathway (Edmonton, 2022): https://www.albertahealthservices.ca/assets/wf/lab/if-lab-hp-ch02-04.202-2-hour-chest-pain-pathway-for-troponin-t-high-sensitivity-hs-tnt-roche-edmonton.pdf
- Canto et al., MI without chest pain, JAMA 2000 (abstract): https://www.ovid.com/journals/jama/fulltext/00005407-200006280-00035~prevalence-clinical-characteristics-and-mortality-among
- Canto et al., age, sex, and MI symptoms, JAMA 2012 (abstract): https://pubmed.ncbi.nlm.nih.gov/22357832/
- Pope et al., missed diagnoses of acute cardiac ischemia, NEJM 2000 (abstract): https://pubmed.ncbi.nlm.nih.gov/10770981/
- Chapman et al., outcomes after type 2 MI and myocardial injury, Circulation 2018: https://pmc.ncbi.nlm.nih.gov/articles/PMC5882250
- Saaby et al., mortality in type 2 MI, American Journal of Medicine 2014 (abstract): https://amjmed.org/mortality-rate-in-type-2-myocardial-infarction-observations-from-an-unselected-hospital-cohort/
- Doudesis et al., CoDE-ACS, Nature Medicine 2023: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10202804/
- Than et al., MI3, Circulation 2019: https://pmc.ncbi.nlm.nih.gov/articles/PMC6749969
- Six et al., HEART score, 2008 (abstract): https://pmc.ncbi.nlm.nih.gov/articles/PMC2442661
- Wong et al., external validation of a sepsis model, JAMA Internal Medicine 2021: https://pmc.ncbi.nlm.nih.gov/articles/PMC8218233/
- Troponin cut-offs:
  - FDA review K162895 (Roche hs-cTnT): https://www.accessdata.fda.gov/cdrh_docs/reviews/K162895.pdf
  - NICE DG40: https://www.nice.org.uk/guidance/dg40/chapter/2-The-diagnostic-tests
  - Abbott hs-cTnI sex-specific limits: https://pmc.ncbi.nlm.nih.gov/articles/PMC7660872
- Joshi et al., INTERHEART South Asia, JAMA 2007 (abstract): https://pubmed.ncbi.nlm.nih.gov/17227980/
- Premature coronary disease at a Jaipur centre: https://pmc.ncbi.nlm.nih.gov/articles/PMC9647652
- NORIN-STEMI sex differences: https://pmc.ncbi.nlm.nih.gov/articles/PMC10308105
- WHO, cardiovascular diseases fact sheet: https://www.who.int/news-room/fact-sheets/detail/cardiovascular-diseases-(cvds)
- Statistics Canada, leading causes of death, 2023: https://www150.statcan.gc.ca/n1/daily-quotidien/250305/t001a-eng.htm
- PHAC, Heart Disease in Canada fact sheet (archived, 2017): https://www.canada.ca/en/public-health/services/publications/diseases-conditions/heart-disease-canada-fact-sheet.html
