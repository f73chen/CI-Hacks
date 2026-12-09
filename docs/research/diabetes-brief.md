# Diabetes Track: Research Brief

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement and rubric may change what applies.

**Read sections 1 and 2 first (about 5 minutes). The rest is reference.**

Background on the task, the data, the clinical basics, the published evidence, and what to check. It doesn't recommend a product or a modelling approach. Product ideas for both tracks are in [track-comparison.md](track-comparison.md). Dataset facts come from the public GIM documentation, and the hackathon version may differ. This isn't clinical guidance.

---

## 1. The task as given

**Official challenge statement:** "Design an AI system that uses patient history, laboratory tests, and medications data and automates the prescription of medications to optimize blood sugar control in the hospital."

**Stage 1 label:** not announced yet. On the orientation call, Amol Verma said the task described in the public GIM documentation, a deterioration prediction task, isn't the task we'll be set.

**The data** (public GIM documentation):
- Real, de-identified encounters from the general internal medicine (GIM) ward at St. Michael's Hospital in Toronto, 2011 to 2019, with stays of at least 30 hours.
- The overview says over 22,000 encounters from about 14,000 patients. The split files listed in the docs add up to 20,366 encounters (16,976 train, 2,405 validation, 985 test).
- The split is by date, with cut-offs on December 1, 2017 and December 1, 2018. The same patient can appear in more than one split. `PATIENT_DK` identifies patients.
- Time is in hours since GIM admission. Negative times are before the ward, for example in the emergency department.

| Table | Contents |
|---|---|
| Encounters | encounter and patient IDs, by split |
| Demographics | age in 5-year bins (20 to 95 in the dictionary) and other fields. Year and month were removed |
| Baseline | average labs and vitals from before GIM admission, possibly including the emergency department. The time window isn't documented |
| Numeric | labs and vitals over time |
| Clinical orders | 165 yes/no order flags: 99 imaging, 20 consults, 10 diet, 7 transfusion, 5 protocol, and others |
| Medication administration | drug class (AHFS code) and administration time |
| Outcomes | ICU transfer, unexpected death, palliative care or expected death, and any of these. A second table has sepsis and respiratory failure. Each is given at 24, 48, and 72 hours |

**Pre-processed tables:** 8-hour windows. Numeric values are averaged within each window, trimmed, and normalized. Gaps are filled (the docs describe carrying values forward with mean imputation), and each value has a "measured" flag and a count of windows since the last measurement. Orders and medications are 0 or 1 per window, and missing orders count as 0.

## 2. Key points

1. **No doses and no weight.** The released medication data has the drug class (AHFS code) and time only: no dose, route, frequency, or drug name. The hospital's system recorded these, but they weren't released. No table has weight, height, or BMI.
2. **Insulin types may or may not be separable.** AHFS has separate codes for rapid-, short-, intermediate-, and long-acting insulin. The docs don't list which codes appear in the data.
3. **The label is unknown.** None of the documented outcomes is about glucose.
4. **Several glucose sources.** Point-of-care glucose (in mmol/L), a second point-of-care source, random lab glucose, arterial glucose from the operating room, and HbA1c. Only the first has a documented unit.
5. **Two order flags may be insulin protocols.** `opcoivinslow` and `opcoivinshi` are labelled "Protocol order". Their names suggest IV insulin protocols, but that's unconfirmed.
6. **Canadian guidance gives thresholds, targets, and graded recommendations, some based on consensus.** Diabetes Canada (2018) defines hospital hyperglycemia as glucose above 7.8 mmol/L and suggests changing therapy at 3.9 mmol/L or below. Its ward targets are consensus (Grade D). Its preference for scheduled basal-bolus-correction insulin over correction-only insulin is Grade A.
7. **Published low-glucose models aren't directly comparable.** They studied insulin-treated patients and used doses and weight. Their AUROCs range from 0.77 to 0.90, depending on the threshold and design. In the larger study, 9% of alerts were true lows at 82% sensitivity.
8. **Insulin dosing tools exist, with evidence from mixed study designs.** This research found one randomized trial of AI titration (physicians confirmed each dose), observational and company-authored studies of computerized protocols, a conference abstract, and a simulation study of LLM dosing.

## 3. Clinical background

### Canadian guidance (Diabetes Canada 2018, chapter 16)

- **Hyperglycemia in hospital:** any glucose above 7.8 mmol/L.
- **Hypoglycemia:** the chapter suggests changing glucose-lowering therapy at 3.9 mmol/L or below. Its sample order sets use below 4.0 mmol/L.
- **Targets:**

| Setting | Target (mmol/L) | Basis |
|---|---|---|
| Ward, not critically ill | 5.0 to 8.0 before meals; random values under 10.0 | Recommendation 5, Grade D (consensus) |
| Critically ill | 6.0 to 10.0 | Recommendation 6: upper limit Grade B, lower limit Grade D |
| Acute coronary syndrome | 7.0 to 10.0 | Table 1 |
| Other surgery | 5.0 to 10.0 | Table 1 |
| Heart bypass surgery, during the operation | 5.5 to 11.1 | Table 1 |

- **Insulin regimen:** scheduled basal (background), bolus (mealtime), and correction insulin is recommended over correction-only "sliding scale" insulin (Recommendation 4, Grade A).
- **Starting doses:**
  - The studies the chapter cites started at 0.4 to 0.5 units/kg/day, with 40 to 50% as basal.
  - Diabetes Canada's sample subcutaneous order set uses 0.3 units/kg/day if age is over 70 or eGFR is under 60, 0.4 if glucose is under 11.0, and 0.5 if glucose is over 11.0, BMI is over 27, or the patient is on steroids.
  - All of these need weight.
- **Not eating:** basal insulin shouldn't be withheld.
- **Non-insulin drugs:** can usually continue in stable patients. Stop them if eating is irregular, the kidneys are failing, or IV contrast is given.
- **Monitoring:**
  - before meals and at bedtime if eating
  - every 4 to 6 hours if nothing by mouth (NPO) or on continuous tube feeds
  - every 1 to 2 hours on IV insulin
- **Steroids:** monitoring may be considered for 48 hours after starting them. Basal-bolus-correction insulin worked better than correction-only in steroid-treated patients.
- **Hypoglycemia protocols:** recommended, including treatment that nurses can start and glucagon when there's no IV access (Recommendation 9).
- **Causes of lows the chapter names:** eating less, stopped tube or IV nutrition, and lower steroid doses.
- **Why it matters:** the chapter links high glucose in hospital to complications, longer stays, and death.
- **Sample order sets:** Diabetes Canada publishes five, for subcutaneous insulin, IV insulin, ICU insulin infusion, hypoglycemia, and acute coronary syndrome. Its page notes that some of these tools haven't been validated.

### Other countries

- **US (ADA Standards of Care 2025, Section 16):**
  - Reassess the treatment plan when glucose falls below 70 mg/dL (3.9 mmol/L) (Recommendation 16.13).
  - Use validated written or computerized order sets (Recommendation 16.2, Grade B).
  - The 2026 edition came out December 8, 2025.
- **India:** RSSDI published guidelines for managing hyperglycemia in hospitalized patients, adapted to Indian settings, in 2025. Indian guidelines (ICMR 2018, RSSDI) report glucose in mg/dL.
- **Converting:** 1 mmol/L is about 18 mg/dL (18.02).

## 4. Documented problems

| Problem | Evidence | Setting and limits |
|---|---|---|
| How often lows happen | 15.9% of admissions had at least one low (70 mg/dL or below). 3.1% of 1.6 million glucose readings were followed by a low within 24 hours (Mathioudakis 2021) | Five Johns Hopkins hospitals, 2014 to 2018; patients on subcutaneous insulin; admissions without a recorded weight excluded |
| Drug-associated lows | 49% of patients with lows (1,635 of 3,349) were on glucose-lowering drugs. In the same study, drug-associated lows weren't linked to higher mortality; the authors linked the mortality to other illnesses (Boucai 2011) | One US centre, 2007. "Drug-associated" means the patient was on these drugs; it doesn't show they caused the low |
| One order set: fewer lows, more highs | A computerized insulin order set cut lows (from 1.92% to 1.61% of readings), but readings above 200 mg/dL rose (from 24.02% to 27.27%). A second phase showed the same pattern | NewYork-Presbyterian/Weill Cornell, 2010 vs 2011 (second phase on one medicine unit, 2012 vs 2013); observational |
| High glucose | Linked to complications, longer stays, and death (Diabetes Canada chapter 16) | Guideline summary |
| Steroids | Raise glucose. The chapter suggests considering monitoring for 48 hours | Guideline |

## 5. Published models and tools

**Predicting low glucose**

Only low-glucose prediction models are reviewed here. That reflects what was researched, not a guess at the label.

| Study | Setting | Outcome | Inputs | Results |
|---|---|---|---|---|
| Mathioudakis 2018 | Johns Hopkins Hospital, 2013 to 2015; patient-days with subcutaneous insulin | Low glucose below 54 mg/dL (3.0 mmol/L), and at or below 70 mg/dL (3.9) | For the below-54 model: sex, weight, insulin doses, glucose mean, minimum and variability, diet status, diabetes type, kidney disease stage, and steroids | c-statistic 0.80 (below 54) and 0.77 (70 or below) |
| Mathioudakis 2021 | Five Johns Hopkins hospitals, 2014 to 2018; 54,978 admissions with subcutaneous insulin; built at the largest hospital and tested at the other four | Low glucose (70 mg/dL or below) within 24 hours of each reading | 43 predictors, including doses and weight; stochastic gradient boosting | AUROC 0.90 internally and 0.86 to 0.88 at four other hospitals. PPV 0.09 at sensitivity 0.82 |

**Dosing tools**

| Tool | Evidence | Limits |
|---|---|---|
| AI insulin titration (Ying 2025) | Randomized trial of 149 patients with type 2 diabetes (HbA1c 7 to 11%) at three Shanghai centres, over 5 days. Time in range was 76.4% with the AI against 73.6% with senior endocrinologists, which met the noninferiority margin of 6 points. Physicians confirmed doses on daily rounds and adopted 752 of 760 recommendations | Endocrinology wards; short follow-up |
| Glucommander (Glytec) | Lows below 70 mg/dL in 1.9% of readings, against 2.6% and 2.8% with provider-managed insulin. No significant difference below 40 mg/dL | Retrospective crossover, 993 patients at 9 hospitals (not named; study dates not given). Four authors were company employees |
| EndoTool IV (Monarch Medical) | Severe lows (below 40 mg/dL) in 0.005% of 362,901 readings, against 0.23% under a paper protocol. 17,838 patients at 19 Advocate Health hospitals, 2023 to 2025 | Conference abstract (AACE 2026). Retrospective before-and-after. IV insulin only |
| Computerized order set (Weill Cornell) | Fewer lows and more highs (section 4) | One hospital, observational |

**LLMs dosing insulin (Luo and Zhu 2025, preprint):** in a type 1 diabetes simulator, open LLMs dosing without task-specific training made arithmetic errors, misread timing, and overdosed when prompted to reason step by step. They were also comparable to or better than trained reinforcement-learning agents, especially for stable patients. The authors end on a "cautious yet optimistic" note. It's a simulation only.

## 6. What to check in the data

| Detail | Why it matters | What to check or ask |
|---|---|---|
| Encounter counts | The docs give over 22,000, but the listed files total 20,366 | The actual counts |
| Age range | The dictionary says 20 to 95, and the background section says 20 to 100 | The actual range |
| AHFS codes | AHFS separates insulins by how long they act | Which codes appear |
| Protocol orders | `opcoivinslow` and `opcoivinshi` may be IV insulin protocols | Ask the organizers |
| Glucose sources | Two point-of-care sources, lab glucose, and arterial glucose | Which one the label uses, and how they overlap |
| Units | Only point-of-care glucose has a documented unit | Units for creatinine and other labs |
| Pre-processed tables | Normalized and imputed. The handbook advises training on raw SI units (or exporting the scaler) so Stage 2 can pass real values | Which raw tables are available |
| Measurement frequency | How often glucose is checked may reflect how sick the patient is or their treatment | The "measured" flags and counts |
| Patient overlap | The same patient can be in more than one split | Leakage across splits |
| Time span | The split is by date across 2011 to 2019 | Changes in practice over the years |
| Kidney function | eGFR isn't given and can only be approximated: age is binned, creatinine units aren't documented, and pre-processed values are normalized | Whether a usable kidney feature exists |
| Weight | Not recorded | Whether any proxy exists |
| Baseline window | Not documented | Ask the organizers |

**AHFS codes** (checked against ASHP's 2019 list; check them against the codes in the data):

| Drug group | AHFS code |
|---|---|
| Insulins | 68:20.08, with subclasses 68:20.08.04 (rapid-acting), .08 (short-acting), .12 (intermediate-acting), and .16 (long-acting) |
| Sulfonylureas | 68:20.20 |
| Biguanides (metformin) | 68:20.04 |
| SGLT2 inhibitors | 68:20.18 |
| DPP-4 inhibitors | 68:20.05 |
| GLP-1 drugs (incretin mimetics) | 68:20.06 |
| Corticosteroids | 68:04 |

## 7. Possible Stage 1 framings

The organizers will set the label, and it may not match any of these. They're listed to help prepare, in no particular order.

- **What's predicted:** any out-of-range glucose, a high or a low glucose, time in range, whether a drug class such as insulin is given, or an encounter-level outcome.
- **Thresholds:** for highs, for example above 7.8 or above 10.0 mmol/L. For lows, 3.9 or below, or under 3.0.
- **Unit of prediction:** each encounter, each 8-hour window, or each glucose reading.
- **Horizon:** the next window, the next 24 hours, or the rest of the stay.
- **Population:** all encounters, or only those on insulin or other glucose-lowering drugs.

## 8. International perspective

**Canada** (Diabetes Canada's 2024 estimates)
- 4.0 million people (10%) have diagnosed diabetes. That's 5.8 million (15%) counting undiagnosed type 2, and 11.9 million (30%) counting prediabetes.
- Diabetes Canada says diabetes contributes to 40% of heart attacks and 30% of strokes, and that all-cause mortality is about twice as high in people with diabetes.

**India**
- ICMR-INDIAB surveyed 113,043 people in 31 states and union territories, with data collected from 2008 to 2020 (Lancet Diabetes & Endocrinology, 2023). 11.4% had diabetes and 15.3% had prediabetes. Government sources put these at about 101 million and 136 million people.
- Indian guidelines report glucose in mg/dL, and RSSDI has a 2025 guideline for hyperglycemia in hospital (section 3).

**South Asian risk:** Ontario studies found higher diabetes risk at a lower BMI, and earlier onset, in South Asian residents (details in [canada-india-context-brief.md](canada-india-context-brief.md)). The GIM data doesn't record ethnicity.

## 9. Open questions for mentors and organizers

**Label and data**
1. What's the Stage 1 label: what's predicted, at what threshold, for what unit, and over what horizon?
2. Which glucose source does the label use?
3. Which AHFS codes appear, and do they separate basal from rapid insulin?
4. What are `opcoivinslow` and `opcoivinshi`?
5. What units do creatinine and other labs use?
6. Is weight recorded anywhere?
7. Does the hackathon data match the public docs (counts, columns, age range)?

**Clinical**
1. What does "automates the prescription" mean to the organizers: a drafted order for sign-off, a recommendation, or automatic adjustment?
2. Which insulin order sets does St. Michael's use?
3. What are the most common causes of lows on the ward?
4. How much extra work from a new tool would ward staff accept?

## 10. Glossary

- **Basal, bolus, and correction insulin:** background long-acting insulin, mealtime insulin, and extra insulin for high readings.
- **Sliding scale:** correction-only insulin.
- **NPO:** nothing by mouth.
- **Point-of-care (POC) glucose:** a fingerstick reading.
- **HbA1c:** average glucose over about three months.
- **Sulfonylureas:** oral drugs that make the pancreas release insulin.
- **Metformin, SGLT2 inhibitors, DPP-4 inhibitors, GLP-1 drugs:** other glucose-lowering drug classes.
- **eGFR:** kidney function estimated from creatinine, age, and sex.
- **AHFS:** the American Hospital Formulary Service drug classification used in the GIM data.
- **Time in range:** the share of readings or time within a target glucose range.
- **Model metrics:**
  - c-statistic or AUROC: how well a model ranks cases above non-cases.
  - PPV: the share of alerts that are true.

## Sources

"Abstract" means only the abstract or summary was available.

- Official: [the Cohere handbook](../official/cohere-technical-handbook.pdf) and the orientation call transcript (not in this repo)
- GIM dataset documentation: https://gim-docudash.netlify.app/docs/ (print view: https://gim-docudash.netlify.app/docs/_print)
- Diabetes Canada 2018 Clinical Practice Guidelines, chapter 16, In-Hospital Management of Diabetes: https://www.diabetes.ca/chapter-16
- Diabetes Canada sample order sets: https://www.diabetes.ca/in-hospital-management-of-diabetes
- ADA Standards of Care 2025, Section 16: https://pmc.ncbi.nlm.nih.gov/articles/PMC11635037 and the 2026 summary of revisions: https://pmc.ncbi.nlm.nih.gov/articles/PMC12690167
- RSSDI 2025 guidelines for hyperglycemia in hospitalized patients (abstract): https://www.springermedicine.com/insulins/insulins/rssdi-clinical-practice-guidelines-for-the-management-of-hypergl/52132224
- Indian guidelines in mg/dL:
  - ICMR standard treatment workflow, type 2 diabetes: https://icmr.gov.in/icmrobject/uploads/STWs/1726567245_diabetes_mellitus_type_2.pdf
  - RSSDI 2022 recommendations: https://link.springer.com/content/pdf/10.1007/s13410-022-01129-5.pdf
- Mathioudakis et al. 2018, insulin-associated hypoglycemia model: https://pmc.ncbi.nlm.nih.gov/articles/PMC5841507
- Mathioudakis et al. 2021, machine learning for near-term hypoglycemia: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7794667/
- Boucai et al. 2011, hypoglycemia-associated mortality: https://pmc.ncbi.nlm.nih.gov/articles/PMC3200530/
- Computerized insulin order set at Weill Cornell: https://pmc.ncbi.nlm.nih.gov/articles/PMC5605296
- Glucommander study: https://pmc.ncbi.nlm.nih.gov/articles/PMC5375075
- EndoTool IV, AACE 2026 (abstract): https://www.ccjm.org/page/aace-2026/computerized-intravenous
- Ying et al. 2025, AI insulin titration trial: https://pmc.ncbi.nlm.nih.gov/articles/PMC12059970
- Luo and Zhu 2025, LLMs as insulin dosing agents (abstract): https://arxiv.org/abs/2508.04755
- AHFS classification, 2019 list: https://www.oregon.gov/obnm/Documents/Formulary%20Information/AHFSClassificationwithDrugs2019.pdf
- ICMR-INDIAB (abstract): https://researcher.manipal.edu/en/publications/metabolic-non-communicable-disease-health-report-of-india-the-icm/ and government figures: https://pib.gov.in/PressReleasePage.aspx?PRID=2084144
- Diabetes Canada 2024 backgrounder: https://www.diabetes.ca/research-(1)/advocacy-reports/national-and-provincial-backgrounders/diabetes-in-canada
