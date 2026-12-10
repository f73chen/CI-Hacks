# Product Direction Evidence

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement may change what applies.

**Read sections 1 and 7 first (about 6 minutes). The rest is reference.**

Evidence on each way a product can vary, checked against the same standard for both tracks. It also covers directions that combine the strongest evidence, a bank of facts for the pitch, and evidence on clinician time and resource use. It informs the team's choice but doesn't make it. Thursday's challenge briefing may change what fits.

---

## 1. How to read this

- **Same standard for every option:**
  - how big the problem is, with Canada and India first
  - whether acting on it has been shown to help
  - whether the hackathon data supports it
  - what an AI layer would add

  Each research pass covered both tracks, so heart and diabetes got the same lens.
- **Grades:**
  - **Strong:** systematic reviews, national statistics, or several large consistent studies.
  - **Moderate:** one large study, or several smaller consistent ones.
  - **Limited:** small, single-site, or observational studies with major limits; simulations; opinion.
  - **Mixed:** good-quality studies disagree.
- **Limits:**
  - Most evidence comes from the US, the UK, and Europe, and much of it is observational.
  - Canadian and Indian figures are used where they exist, and every figure carries its setting and year.
  - "Preprint" means not yet peer reviewed.

## 2. Moments

| Moment | Heart attack | Diabetes |
|---|---|---|
| **Arrival and first hours** | **Problem (Moderate):** 2.1% of AMI patients had been sent home from a Canadian ED in the week before admission (published 2006). A third of MI patients arrived without chest pain in a US registry (1994 to 1998). **Acting (Mixed):** a more sensitive troponin test (High-STEACS, 48,282 patients) raised angiography in reclassified patients from 4% to 11%. It didn't reduce MI or cardiovascular death at one year. An AI-ECG alert trial cut deaths (section 3) | **Problem (Moderate):** across 12 studies, a median 34.5% of screened inpatients had high glucose. A median 18.9% of those had diabetes-range HbA1c without a diagnosis (systematic review, 2022). **Acting (Moderate):** in a cluster RCT (8 wards, 1,002 inpatients), electronic identification plus specialist care within 24 hours cut adverse glucose days by 24% and hospital-acquired infections (OR 0.20). A Cochrane review found basal-bolus lowered glucose 0.8 mmol/L more than sliding scale, but all nine severe lows were on basal-bolus (low certainty) |
| **Inpatient days and rounds** | **Problem (Moderate):** among patients with myocardial injury or infarction in High-STEACS, 14% had type 2 MI and 31% injury without MI. **Acting (None found):** the trial's authors say no randomized evidence yet guides type 2 MI treatment | **Problem (Strong):** in England's 2019 national audit, two in five insulin-treated inpatients' charts had an insulin error, and 7% of inpatients with diabetes had a severe low in a week. No Canadian or Indian equivalent was found. **Acting (Moderate):** the proactive-care RCT above and the remote glucose service in section 3. An insulin order set cut lows but raised highs |
| **Overnight and off-hours** | **Problem (Strong, small effect):** off-hours arrival was linked to slightly higher short-term mortality (OR 1.06; 48 studies, cohorts 1987 to 2013) and 14.8 minutes longer to angioplasty in STEMI. **Acting:** none found | **Problem (Limited):** at one Indian hospital, about 55% of insulin-treated inpatients with lows had them around midnight to 6 am. **Acting (Limited):** glucose-monitor alerts cut lows in a small RCT, but not significantly overnight. **Data:** the GIM data counts hours from admission, with no clock time |
| **Discharge** | **Problem (Moderate):** under usual care, 62% of Kerala MI patients left on optimal medications (2018 trial). In Ontario, 57.8% of women and 67.2% of men were referred to cardiac rehab. **Acting (Strong, modest):** interventions raised rehab uptake (RR about 1.2) but not event rates. **Data:** not supported, since there's no post-discharge data | **Problem (Moderate):** among older US veterans with diabetes who weren't on insulin, 9.8% left hospital with intensified diabetes drugs. Intensification was linked to about twice the 30-day severe lows (115 hospitals, 2011 to 2016). **Acting (Limited)** |
| **After the fact (audit)** | **Problem (Moderate):** in one US system, 1.3% of MI hospitalizations followed a probable missed ED diagnosis (2020 study). **Acting (Moderate, mostly null):** Ontario's public report cards (86 hospitals) left care processes unchanged, though 30-day mortality fell 2.5 points. A 63-hospital quality programme in Kerala improved prescribing but not events | **Problem (Strong):** the England audit figures above. **Acting (Moderate):** audit and feedback improves practice by a median 2.7 percentage points (Cochrane, 292 studies). Effects were larger with individual data, comparison with top peers, and action plans. No diabetes-specific trial was found |

## 3. Users

| User | Heart attack | Diabetes |
|---|---|---|
| **Physician** | **Acting (Moderate):** in an RCT of 15,965 hospital patients in Taiwan, AI-ECG alerts to physicians cut 90-day all-cause mortality from 4.3% to 3.6% (HR 0.83). The model predicted death risk, not MI | **Problem (Strong):** the England audit. **Acting (Limited):** a review of insulin-dosing software found mostly low-quality studies. One RCT of AI titration with physician confirmation was noninferior (Shanghai, 2025) |
| **Nurse** | **Problem (Moderate, old data):** half (50.3%) of Ontario MI patients were triaged as low acuity, delaying ECG and treatment (2000 to 2001) | **Problem (Strong):** 7% had a severe low in a week (England). **Acting (Limited):** nurse-run protocols, single-site |
| **Pharmacist** | **Problem:** none found for early MI detection | **Problem (Moderate):** in 2019, 74% of English sites had no specialist inpatient diabetes pharmacy service. In 2023/24, 69% of 151 responding Canadian hospitals lacked lab-result alerts that prompt therapy changes. **Acting (Limited):** a pharmacist-driven protocol cut severe lows 74% in high-risk inpatients, and physicians accepted 77 to 81% of its changes (retrospective) |
| **Diabetes or specialist team** | Not researched | **Acting (Limited to moderate):** a virtual glucose service at three UCSF hospitals sent a daily glucose report plus remote insulin advice. It was followed by 39% fewer hyperglycemic and 36% fewer hypoglycemic patient-days (observational, 2012 to 2015). In England, 18% of hospitals had no diabetes inpatient specialist nurse (2019) |
| **Patient or family** | **Acting (Moderate):** a chest-pain decision aid that showed patients their risk cut observation admissions from 52% to 37% (RCT, 2016) | **Acting (Limited):** a care-transition pilot was null |
| **Quality or ward manager** | **Problem (Moderate):** 1 in 17 Canadian hospital stays involved harm (2025 to 2026, not MI-specific). **Acting (Moderate for process):** the Kerala quality programme above | **Problem (Strong):** 30% of drug charts had a medication error (England). **Acting (Limited):** self-reported quality-improvement gains |

**Both tracks:**
- Patients who speak neither English nor French have a 30% higher rate of harmful hospital events (CIHI, 2016 to 2019 data).
- In an RCT, GPT-4 access didn't improve physicians' diagnostic reasoning (76% vs 74%), though GPT-4 alone scored 92%.
- In another RCT, people using LLMs identified relevant conditions in under 34.5% of cases, while the LLMs alone did so in 94.9%.

## 4. Automation level and agency

| Option | What's at stake if wrong | Evidence |
|---|---|---|
| **Inform** | False reassurance, missed cases | The AI-ECG RCT above. Decision support that was automatic, in the workflow, timely, and recommended an action improved practice in 30 of 32 such systems (review, 2005). On average, decision support raised adherence by 5.8 points (meta-analysis, 2020) |
| **Recommend** | Bad advice followed | The HEART Pathway cut testing by 12 points and stays by 12 hours (RCT, 282 patients, 2015). The UCSF remote advice above |
| **Draft an order or note** | Drafts anchor what clinicians accept | An MI order set: all five guideline therapies in 50% vs 36% of patients (observational). An insulin order set cut lows but raised highs |
| **Act after sign-off** | Rubber-stamping | Physicians accepted 752 of 760 AI insulin recommendations (98.9%) in a noninferiority RCT. Wrong advice raised error risk (RR 1.26, systematic review of automation bias) |
| **Fully automatic** | Direct harm | Closed-loop insulin on general wards raised time in range from 41.5% to 65.8% (RCT, 2018) |
| **Fixed pipeline** | Testable | Every tool with outcome evidence here ran a fixed pipeline, including CHARTwatch, the AI-ECG alerts, the HEART Pathway, the order sets, and the titration RCT. Retrieval raised GPT-4's medical-question accuracy from 73% to 80% (review) |
| **Model chooses some steps** | Missing information | Older open models (Llama 2-based) diagnosed 59 to 68% of 2,400 abdominal-pain cases when given all the information, and 46 to 55% when they had to gather it themselves (2024) |
| **Model plans several steps** | More failure points | A company's planning orchestrator scored 80% on hard diagnostic cases, against 20% for unaided physicians (preprint). Agents completed 54% of action tasks in a simulated health record (preprint) |
| **Several models check each other** | False consensus | Results disagree. In one audit, multi-agent systems overruled correct minority answers in up to 19% of cases (preprint) |

**Regulation:**
- **Health Canada:**
  - Software stays outside device rules only if it meets four criteria:
    - It doesn't analyze medical images or signals.
    - It displays or analyzes medical information.
    - It only supports the clinician or patient.
    - It doesn't replace clinical judgement. The user must be able to independently review the basis for its recommendation.
  - Software that drives treatment in a critical situation is Class III.
  - A dose calculator whose inputs the user can check isn't regulated.
  - Software that detects diabetic emergencies from a glucose monitor and informs treatment is Class III.
- **India:** ICMR's guidelines require human oversight and manual override for all health AI.

## 5. Scope

| Scope | Evidence |
|---|---|
| **One patient** | The AI-ECG RCT (positive) |
| **A ward** | CHARTwatch, the early-warning system on St. Michael's general medicine unit (the source of the diabetes dataset):<br>- **Alerts:** it paged physicians and charge nurses. High-risk alerts started a set response that included physician reassessment within an hour.<br>- **Deaths:** non-palliative deaths fell from 2.1% to 1.6% (adjusted RR 0.74, 0.55 to 1.00; 13,649 admissions; 2016 to 2022).<br>- **Control units:** they didn't change, but the comparison with them wasn't statistically significant.<br>- **Accuracy:** the model's PPV was 31% at 53% sensitivity.<br>- **Side effect:** low-risk patients had more ICU transfers (RR 1.39).<br>- **Authorship:** the first author, Amol Verma, spoke on the orientation call |
| **The hospital** | UCSF's hospital-wide glucose report (section 3). Hospital-level programmes for MI, such as Ontario's report cards and Kerala's programme, improved processes more than outcomes |

## 6. Interface

Details are in [clinical-ui-ux-evidence.md](clinical-ui-ux-evidence.md). In short:
- Worklists with nudges have randomized support.
- Dashboards have limited evidence.
- Chat assistance didn't improve physicians' or patients' accuracy in RCTs.
- Ambient scribes gave mixed results.

## 7. Directions that combine the evidence

Each direction combines options from sections 2 to 6. None is decided.

### Strongest combined evidence

These have a large documented problem, evidence that acting helps, data that supports them, and a real role for AI.

**Ward glucose worklist with drafted, cited advice for a specialist, pharmacist, or physician to sign** (diabetes)
- **What:** a daily list of patients at risk of lows or highs, including those whose situation changed and whose plan didn't. Examples of such changes are nothing by mouth, steroids, or kidney function. Each patient gets a drafted, cited recommendation that a person signs.
- **Problem (Strong):** insulin errors on two in five insulin-treated charts, and severe lows in 7% (England, 2019). 69% of responding Canadian hospitals lacked lab-result alerts that prompt therapy changes.
- **Acting (Moderate):** proactive specialist care (RCT, minus 24% adverse glucose days), remote glucose advice (observational, minus 39% highs and minus 36% lows), and a pharmacist protocol (retrospective, minus 74% severe lows).
- **Data (partly supported):** if the diabetes target is about lows or highs, the Stage 1 model could rank that risk from glucose, drug-class, and order data. With no doses or weight, the advice needs guideline rules plus facts from the note or the user.
- **What AI could add:** extracting missing facts, calling the model, retrieving guideline text with citations, and drafting the note.
- **Risks:** rubber-stamping (98.9% acceptance in one trial), and order sets that cut lows but raised highs.

**First-hours flag with its reasons, the next test, and a named responder** (heart)
- **What:** within the first six hours, a flag for possible MI that gives its reasons, what's missing, and the next test that would most change the estimate. It goes to the physician and the triage or charge nurse, with a set response.
- **Problem (Moderate):** 2.1% of AMI patients had been sent home from a Canadian ED in the previous week (older data). A third arrive without chest pain (older US data).
- **Acting (Mixed to moderate):** AI-ECG alerts cut deaths (RCT; death-risk model). CHARTwatch's set response ran on the same ward (nonrandomized). The HEART Pathway cut testing and stays (RCT).
- **Against:** detecting more injury alone didn't improve outcomes (High-STEACS). The tools with outcome evidence paired a flag with a next step. Separating type 1 from type 2 MI is one option, if the data allows it.
- **Data (supported):** the defined label and the six-hour window.
- **What AI could add:** symptom extraction from the note (including negation), guideline retrieval with citations, and calling the model.
- **Risks:** alert burden, over-testing, and rubber-stamping.

### Promising, with specific gaps

**Admission glucose check and first plan, with a home-medication review** (diabetes)
- **Why:** a median 34.5% of screened inpatients had high glucose (review). Proactive care within 24 hours helped (RCT). Medication-history errors at admission occurred in up to 67% of patients (review, 2005).
- **Gaps:** basal-bolus insulin brought more severe lows (low-certainty review). Home medications would have to come from the note.

**Troponin stewardship: safe rule-out and fewer unneeded tests** (heart)
- **Why:** in 14 Texas hospitals, 79% of raised troponins came from visits with a non-MI main diagnosis. Type 2 MI and injury are common among raised troponins (High-STEACS). An early rule-out pathway cut emergency stays from 10.1 to 6.8 hours, without more MI or cardiac death at one year. Safety at 30 days wasn't shown.
- **Gaps:** the risk of a missed MI. Emergency evidence may not carry over to GIM. It also depends on whether the label counts type 2 MI.

**Feedback to a ward or hospital, with drafted action plans** (both; diabetes data fits best)
- **Why:** audit and feedback improves practice by a median 2.7 points (292 studies), more with individual data, peer comparison, and action plans.
- **Gaps:** hospital-level report cards changed processes more than outcomes. The data probably doesn't identify clinicians, so a prototype would work at ward or hospital level. The heart data has five hospitals.

**Handoff and escalation packet** (both)
- **What:** the model's risk, pending items, and if-then plans, in the I-PASS handoff format.
- **Why:** the I-PASS programme cut medical errors 23% and preventable adverse events 30% in nine paediatric residency programmes.
- **Gaps:** LLM-written emergency handoff notes were rated slightly less safe than physicians' (4.06 vs 4.50 out of 5). If an LLM writes the packet, a citation for every line is one safeguard.

**Threshold and workload simulator** (both)
- **What:** alerts per day, catches, and misses at each threshold.
- **Why:** clinicians override 46 to 96% of alerts (systematic review). A widely used sepsis model alerted on 18% of stays and missed 67% of cases. Deployed systems set their thresholds against staff workload.
- **Gaps:**
  - Summary curves would need to leave HDN, so ask the organizers.
  - It can also be a panel inside any direction.

### Depend on the data or less tested

**Atypical-presentation and equity check** (heart)
- **What:** non-chest-pain warning signs in notes, and follow-through by sex, age, income, and hospital.
- **Why:** a third of MIs come without chest pain (older US data). Women in Delhi had less PCI and higher mortality after STEMI. In Ontario, fewer women than men were referred to cardiac rehab. In Scotland, sex-specific troponin cut-offs found 42% more injury in women, who still got less treatment, with no outcome gain.
- **Gaps:** it works only if the synthetic data contains these patterns, so check first.

**Discharge safety check** (diabetes)
- **What:** flag intensified diabetes drugs, plan follow-up, and draft plain-language instructions.
- **Why:** intensification at discharge was linked to about twice the 30-day severe lows (older US veterans).
- **Gaps:** limited evidence. Discharge medicines may not be in the data.

**Transfer support for hospitals without a cath lab** (heart)
- **Why:** India's STEMI guideline sets five facility levels, and the lowest stabilizes and transfers. 36% of Canadians aged 40 and over lived more than an hour from a PCI hospital (2006 data).
- **Gaps:** MIs on a GIM ward are rarely STEMI. The model isn't validated in that setting. The Kerala quality programme didn't cut events.

**Risk explanation or decision aid in the patient's language, signed off by a clinician** (both)
- **Why:** a chest-pain decision aid cut observation admissions from 52% to 37% (RCT). Patients who speak neither official language have 30% more harmful events (CIHI).
- **Gaps:** translation errors vary widely by language. In one 2025 study, clinically important errors from AI vs professional translation were 7% vs 7% for Spanish, 52% vs 20% for Chinese, and 92% vs 13% for Somali. No Indian-language evidence was found.

### Weaker evidence as a core feature

- **Several models checking each other:** the results are mixed.
- **Free-form chat for clinicians or patients:** RCTs found no gain in accuracy.
- **Overnight lists for diabetes:** there's no clock time in the GIM data.
- **Voice input:** Cohere Transcribe has no Indian languages and no speaker labels, and scribe trials were mixed.

## 8. Fact bank for the pitch

Each fact gives its source, setting, and year, so it can be defended if asked.

**Heart**
- A third of heart attack patients arrive without chest pain, and their in-hospital death rate was 2.5 times higher (Canto, JAMA 2000; US, 1994 to 1998).
- Heart disease killed 57,890 people in Canada in 2023, the second leading cause of death (Statistics Canada).
- In a 15,965-patient randomized trial, AI-ECG alerts to physicians cut 90-day deaths from 4.3% to 3.6% (Nature Medicine 2024; Taiwan; it predicted death risk, not MI).
- In 14 Texas hospitals, 79% of raised troponin results came from visits with a non-MI main diagnosis (Journal of Hospital Medicine, 2017).
- After STEMI at two Delhi hospitals, one-year mortality was 22% for women and 9% for men (NORIN-STEMI, 2019 to 2020).

**Diabetes**
- In England's 2019 national audit, two in five insulin-treated inpatients' charts had an insulin error, and 7% of inpatients with diabetes had a severe low in a week (NaDIA 2019).
- Across 12 studies, a median 34.5% of screened inpatients had high glucose, and 18.9% of those had undiagnosed diabetes-range HbA1c (Diabetic Medicine, 2022).
- A daily glucose report with remote insulin advice was followed by 39% fewer hyperglycemic and 36% fewer hypoglycemic patient-days (Annals of Internal Medicine 2017; three UCSF hospitals; observational).
- About 101 million people in India have diabetes, and 136 million have prediabetes (ICMR-INDIAB; government figures).
- 4.0 million Canadians have diagnosed diabetes, or 11.9 million (30%) counting undiagnosed diabetes and prediabetes (Diabetes Canada, 2024 estimates).

**Both**
- On St. Michael's general medicine unit, an AI early-warning system was linked to fewer non-palliative deaths, from 2.1% to 1.6% (CHARTwatch, CMAJ 2024). It was nonrandomized, and not significant against control units.
- Patients who speak neither English nor French have a 30% higher rate of harmful hospital events (CIHI; 2016 to 2019 data).
- 1 in 17 Canadian hospital stays involved harm (CIHI, 2025 to 2026).
- Clinicians override 46 to 96% of decision-support alerts (systematic review, 2020).

**Time and resources** (details in section 10)
- In EDs, accelerated chest-pain pathways were followed by 16% fewer admissions, with no significant change in 30-day cardiac events (meta-analysis of 37 studies, 32 of them observational and 4 Canadian, 2024).
- Ward inpatients with diabetes who had a low stayed about four days longer (an association in a meta-analysis of 9 studies, Diabetic Medicine 2019).
- In six Ontario hospitals, 26.2% of patients without diabetes who were given diabetes drugs for high glucose had a low (GEMINI data from 2010 to 2020, J Gen Intern Med 2023).
- Admitted Ontario ED patients spent an average of 20.3 hours in the ED in January 2026, and only 26% met the 8-hour target (Ontario Health).
- Across studies, at most about a third of hospital monitor alarms needed action (systematic review of 32 studies, 2016).

## 9. Cost and disparities

- **Canada:**
  - Circulatory diseases cost about $13 billion (2010 data, PHAC).
  - New diabetes cases were projected to cost $15.36 billion over 10 years (2017 modelling).
- **India:** out-of-pocket payments were 39.4% of health spending in 2021 to 2022 (government figures).
- **Disparities:** the sex gaps in rehab referral (Ontario) and STEMI treatment (Delhi) above, and CIHI's language finding. A search for diabetes-specific disparity evidence wasn't completed.

## 10. Clinician time and resource use

The judging rubric counts saved clinician time and better use of resources as clinical impact. The evidence is firmer for resources than for time:
- **Resource use** (admissions, length of stay, time in the ED) is measured in meta-analyses and official reports.
- **Time per task is small.** Most alerts were closed in under 3 seconds (Duke, 1.2 million alerts). A finger-prick glucose test took a nurse 129 seconds in a simulation. Savings add up only with volume.
- **Health IT often added time.** In a systematic review, 11 of the 21 studies that measured it found more nurse documentation time, and 7 found less (JAMIA 2020).
- **Canadian workload figures come from surveys,** some run by advocacy groups. Ontario's ED figures come from official data.

| | Heart | Diabetes |
|---|---|---|
| **Resource use** | **Strong:** in EDs, accelerated chest-pain pathways were followed by fewer admissions (RR 0.84, 0.79 to 0.89) with no significant change in 30-day cardiac events (RR 0.95, 0.86 to 1.04) (meta-analysis of 37 studies, mostly observational, 4 Canadian, 2024). **Moderate, older:** among privately insured US adults aged 18 to 64 seen in the ED for chest pain without signs of ischemia, testing within 30 days was linked to 36.5 more angiograms per 1,000 people tested over a year, with no significant change in heart attack admissions (2011 to 2012 data). **Chest-pain visits:** pain in the throat and chest was the second most common main problem in Canadian EDs in 2025 to 2026, with 381,489 visits, and 2.6% were admitted. The count covers provinces that report main problems, mainly Ontario, Saskatchewan, Alberta, and the Yukon (CIHI NACRS data tables) | **Strong, association:** ward inpatients with a low stayed 4.1 days longer (95% CI 2.4 to 5.8) and were about twice as likely to die in hospital (meta-analysis, Diabetic Medicine 2019). **Moderate:** in six Ontario hospitals (2010 to 2020, GEMINI data), 26.2% of patients without diabetes who got diabetes drugs for high glucose had a low, and 7.5% a severe low (J Gen Intern Med 2023) |
| **Clinician time and staffing** | **None found:** no estimate of clinician time per chest-pain workup | **Strong, England:** about 90% of hospitals miss recommended diabetes specialist nurse staffing (a GIRFT survey cited by HSSIB, 2026). **Limited:** a finger-prick took a nurse 129 seconds in a simulation |
| **Errors and liability** | **Moderate, older:** in US emergency malpractice claims (2001 to 2015), heart attack was 4.0% of claims. Of the five most common conditions, it had the highest payout rate (39%) | The insulin-error figures in section 2 |

**Both tracks: strain on the system**
- **Ontario ED time:** admitted patients spent an average of 20.3 hours in the ED in January 2026, and only 26% met the 8-hour target (Ontario Health).
- **Ontario ED closures:** 203 temporary closures between July 2022 and June 2023, mostly from nursing shortages (Auditor General of Ontario, 2023).
- **Alarms:** across studies, fewer than 1% to 36% of monitor alarms were actionable (systematic review of 32 studies, 2016).
- **Canadian paperwork:** physicians report 9 hours a week of administrative work, and 47% of it is unnecessary. The unnecessary part equals the work of 9,093 full-time physicians (CMA and CFIB survey, 2026). CFIB is a business lobby group.
- **Canadian nurses:** 57% regularly have more patients than they feel they can safely care for (CFNU survey of 4,703 nurses, 2026). CFNU is a union.
- **India:** about 2.2 nurses per 1,000 people, and about 38.5 lakh (3.85 million) registered nursing personnel (Lok Sabha answer, 2025). The answer doesn't say how many of them practise. In a survey of heart attack survivors from 63 Kerala hospitals, 54% of those with complete data faced catastrophic health spending (2014 to 2016).

**Not found:** time spent adjusting insulin, the cost of an insulin error, the cost or length of stay of a missed MI, Canadian nurses' documentation time, and Indian data on ward workload, crowding, or inpatient diabetes costs.

## Sources

"Abstract" means only the abstract or summary was read. "Preprint" means not peer reviewed.

**Moments and scope**
- High-STEACS, Lancet 2018: https://pmc.ncbi.nlm.nih.gov/articles/PMC6137538
- High-STEACS, sex-specific thresholds in women: https://pmc.ncbi.nlm.nih.gov/articles/PMC6876271
- Missed AMI review (Kwok and Mallen), citing Schull, Annals of Emergency Medicine 2006: https://keele-repository.worktribe.com/OutputFile/451880
- Canto, JAMA 2000 (abstract): see [heart-attack-brief.md](heart-attack-brief.md)
- Thornton-Swan, Diabetic Medicine 2022: https://pmc.ncbi.nlm.nih.gov/articles/PMC9302131/
- Kyi et al., early intervention cluster RCT, Diabetes Care 2019 (abstract): https://acuresearchbank.acu.edu.au/item/8w23x/early-intervention-for-diabetes-in-medical-and-surgical-inpatients-decreases-hyperglycemia-and-hospital-acquired-infections-a-cluster-randomized-trial
- Cochrane, sliding scale insulin (abstract): https://www.cochrane.org/evidence/CD011296_sliding-scale-insulin-non-critically-ill-hospitalised-adults-diabetes-mellitus
- NaDIA 2019:
  - https://digital.nhs.uk/data-and-information/publications/statistical/national-diabetes-inpatient-audit/2019
  - Full report: https://www.hqip.org.uk/wp-content/uploads/2020/11/REF165a_NaDIA2019_Full-Report-v1.0_snapshot_FINAL-13-11-2020.pdf
- Sorita, off-hours MI, BMJ 2014: https://pmc.ncbi.nlm.nih.gov/articles/PMC3898160
- Kant et al., timing of inpatient hypoglycemia, one Indian hospital, 2022: https://pmc.ncbi.nlm.nih.gov/articles/PMC8797821
- Singh et al., Glucose Telemetry System RCT, Diabetes Care 2020: https://pmc.ncbi.nlm.nih.gov/articles/pmid/32759361
- Cochrane, cardiac rehab uptake (abstract): https://pubmed.ncbi.nlm.nih.gov/41733114/
- Gravely et al., rehab referral among women (abstract): https://yorkspace.library.yorku.ca/items/5831a491-e2bc-440b-aebb-025e94d272ad/full
- Discharge intensification, US veterans, JAMA Network Open 2021: https://pmc.ncbi.nlm.nih.gov/articles/PMC8531994/
- Missed MI look-back, Diagnosis 2020 (abstract): https://pubmed.ncbi.nlm.nih.gov/32701479
- Cochrane, audit and feedback, 2025 (abstract): https://researchers.mq.edu.au/en/publications/audit-and-feedback-effects-on-professional-practice/
- Ontario report cards (EFFECT), JAMA 2009: https://hsrlce.utoronto.ca/wp-content/uploads/2014/10/JAMA-2009.pdf
- ACS QUIK, JAMA 2018: https://pmc.ncbi.nlm.nih.gov/articles/PMC5838631
- CHARTwatch (Verma et al.), CMAJ 2024: https://www.cmaj.ca/custom-print/115814

**Users**
- AI-ECG alert RCT (Lin et al.), Nature Medicine 2024: https://www.nature.com/articles/s41591-024-02961-4
- Atzema et al., ED triage of MI, Annals of Emergency Medicine 2009: https://read.qxmd.com/read/19157653/emergency-department-triage-of-acute-myocardial-infarction-patients-and-the-effect-on-outcomes
- Hospital Pharmacy in Canada survey 2023/24 (summary): https://cshp.ca/common/Uploaded%20files/PDFs/Executive-Summary-HPC-Survey-Report-23-24-ENG-FINAL.pdf
- Cook et al., pharmacist-driven glycemic protocol, 2022: https://experts.umn.edu/en/publications/a-pharmacist-driven-glycemic-control-protocol-to-reduce-the-rate-/
- UCSF virtual glucose service, Annals of Internal Medicine 2017 (abstract; read by research agents, not re-checked): https://www.pubmed.gov/28346946/
- Hess et al., chest pain decision aid, BMJ 2016: https://pmc.ncbi.nlm.nih.gov/articles/PMC5152707
- CIHI, language barriers and hospital harm: https://www.cihi.ca/en/news/patients-with-language-barriers-at-higher-risk-of-experiencing-unintended-hospital-harm
- CIHI, patient harm in Canadian hospitals: https://www.cihi.ca/en/patient-harm-in-canadian-hospitals-it-does-happen
- Goh et al., GPT-4 and diagnostic reasoning RCT, JAMA Network Open 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11519755/
- Bean et al., LLMs used by the public, RCT, 2026: https://pmc.ncbi.nlm.nih.gov/articles/PMC12920132/

**Automation, agency, and regulation**
- Kawamoto et al., features of successful decision support, BMJ 2005: https://pmc.ncbi.nlm.nih.gov/articles/PMC555881
- Kwan et al., decision support meta-analysis, BMJ 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7495041
- Mahler et al., HEART Pathway RCT, 2015: https://pmc.ncbi.nlm.nih.gov/articles/PMC4413911/
- Ballesca et al., MI order set, Journal of Hospital Medicine 2014: https://cdn.mdedge.com/files/s3fs-public/pdfs/journals/jhm2149.pdf
- Sinha Gregory et al., insulin order set, 2016: https://pmc.ncbi.nlm.nih.gov/articles/PMC5605296
- Ying et al., AI insulin titration RCT, 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC12059970
- Goddard et al., automation bias review, JAMIA 2012: https://pmc.ncbi.nlm.nih.gov/articles/PMC3240751
- Bally et al., closed-loop insulin on wards, NEJM 2018: https://core.ac.uk/download/162914226.pdf
- Amugongo et al., retrieval-augmented LLMs in healthcare, 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC12157099/
- Hager et al., LLM limitations in clinical decision-making, Nature Medicine 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11405275/
- Nori et al., sequential diagnosis orchestrator (preprint): https://arxiv.org/html/2506.22405v1
- MedAgentBench (preprint): https://arxiv.org/html/2501.14654v2
- Zhu et al., false consensus in multi-agent systems (preprint): https://arxiv.org/pdf/2510.10185
- Health Canada, Software as a Medical Device guidance: https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/application-information/guidance-documents/software-medical-device-guidance-document.html
- Health Canada, classification examples: https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/application-information/guidance-documents/software-medical-device-guidance/examples.html
- ICMR ethical guidelines for AI in healthcare, 2023: https://www.icmr.gov.in/icmrobject/custom_data/pdf/Ethical-guidelines/Ethical_Guidelines_AI_Healthcare_2023.pdf

**Directions from the adversarial review**
- Texas troponin study, Journal of Hospital Medicine 2017: https://cdn.mdedge.com/files/s3fs-public/jhm012050329.pdf
- HiSTORIC early rule-out trial: https://pmc.ncbi.nlm.nih.gov/articles/PMC8177493
- Tam et al., medication history errors at admission, CMAJ 2005: https://www.cmaj.ca/content/173/5/510
- I-PASS handoff programme, NEJM 2014 (abstract): https://pubmed.ncbi.nlm.nih.gov/25372088/
- LLM-written emergency handoff notes, 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11615705
- India STEMI guideline: https://main.mohfw.gov.in/sites/default/files/Fin%20-%20STEMI%20Guidline.pdf
- Distance to PCI hospitals in Canada: https://pmc.ncbi.nlm.nih.gov/articles/PMC3116676
- Alert overrides, systematic review (Poly 2020): https://pmc.ncbi.nlm.nih.gov/articles/PMC7400042/
- Wong et al., external validation of a sepsis model, 2021: https://pmc.ncbi.nlm.nih.gov/articles/PMC8218233
- Martos et al., AI vs professional translation, 2025: https://jamanetwork.com/journals/jamanetworkopen/fullarticle/2839035

**Cost**
- PHAC, Economic Burden of Illness in Canada 2010: https://www.canada.ca/en/public-health/services/publications/science-research-data/economic-burden-illness-canada-2010.html
- Bilandzic and Rosella, cost of diabetes in Canada over 10 years, 2017: https://pmc.ncbi.nlm.nih.gov/articles/PMC5607525
- India health spending (PIB): https://pib.gov.in/PressReleasePage.aspx?PRID=2058791
- The briefs in this folder, for the figures reused from them

**Time and resources**
- Hill, accelerated chest-pain pathways, meta-analysis, PLOS ONE 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11495623/
- Sandhu, testing after chest pain, 2017: https://pmc.ncbi.nlm.nih.gov/articles/PMC5710427/
- CIHI, NACRS emergency department visits data tables, 2025 to 2026: https://www.cihi.ca/sites/default/files/document/emergency-department-visits-apr-2025-mar-2026-data-tables-en.xlsx
- Lake, hypoglycemia and length of stay, meta-analysis 2019: https://pmc.ncbi.nlm.nih.gov/articles/PMC7004204/
- EMERGE, Ontario hyperglycemia without diabetes, J Gen Intern Med 2023 (abstract, plus the full preprint): https://pesquisa.bvsalud.org/portal/resource/en/mdl-36746830 and https://www.medrxiv.org/content/10.1101/2022.08.23.22279142.full.pdf
- HSSIB, insulin safety investigation, 2026 (staffing figure from section 3.2.12): https://www.hssib.org.uk/patient-safety-investigations/insulin-supporting-safe-administration-in-inpatient-settings/investigation-report/
- Davasgaium, finger-prick time simulation, 2025: https://www.frontiersin.org/journals/clinical-diabetes-and-healthcare/articles/10.3389/fcdhc.2025.1517161/pdf
- Wong, emergency malpractice claims, 2021: https://pmc.ncbi.nlm.nih.gov/articles/PMC7972370
- Ontario Health, time spent in emergency departments: https://ontariohealth.ca/system/reporting/performance/time-spent-in-emergency-departments
- Auditor General of Ontario, emergency departments, 2023 (first part read): https://www.auditor.on.ca/en/content/annualreports/arreports/en23/AR_emergencydepts_en23.pdf
- Paine, monitor alarms, systematic review 2016: https://cdn.mdedge.com/files/s3fs-public/pdfs/journals/jhm2520.pdf
- Elias, time per alert, Applied Clinical Informatics 2019: https://pmc.ncbi.nlm.nih.gov/articles/PMC6881214
- Moore, health IT and documentation time, systematic review 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7309250
- CMA and CFIB, administrative burden, 2026 (summary): https://digitallibrary.cma.ca/link/digitallibrary1478
- CFNU, National Nurses Survey, 2026: https://nursesunions.ca/wp-content/uploads/2026/04/CFNU-National-Nurses-Survey-2026_Final.pdf
- Lok Sabha answer on nursing personnel, 2025: https://eparlib.sansad.in/bitstream/123456789/3015026/1/AU4811_PZ1pou.pdf
- Mohanan, catastrophic spending after heart attack in Kerala, 2019: https://pmc.ncbi.nlm.nih.gov/articles/PMC6537817/
