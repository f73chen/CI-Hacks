# Stage 1 Methods Evidence

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement may change what applies.

**Read the table in section 1 first (about 3 minutes). The rest is reference.**

What published evidence says about building and checking the Stage 1 model, for either track. The judging rubric makes the prediction task a quarter of the score, and names data leakage as its example of a "major flaw" [Rubric]. Stage 1 prep code may draw on this evidence. Any that does is inspiration, written before kickoff, and its headers list its assumptions ([stage1/README.md](../../stage1/README.md)). This evidence doesn't choose a model family, features, or track.

---

## How to read this

- **Labels**, as in the repo's [AGENTS.md](../../AGENTS.md), which uses [Research] for both strengths:
  - **[Rubric], [Handbook], [Call], [Docs]:** confirmed by the organizers' documents or the orientation call.
  - **[Research: strong]:** systematic reviews, official reporting guidelines, or several large consistent studies.
  - **[Research: moderate]:** one large study, or several smaller consistent ones.
  - **[Option]:** weaker evidence or our own reasoning. Listed as unranked choices.
- **Limits:**
  - Most evidence comes from ICU or other hospital data, not general medicine wards or synthetic data.
  - "Preprint" means not peer reviewed. "Abstract" means only the abstract was read.

## 1. Summary

| Practice | Label | Why |
|---|---|---|
| Run a regularized logistic regression on the same folds as any other model | [Research: strong] | In comparisons at low risk of bias, machine learning did no better than logistic regression on average |
| Which model family to submit | [Option] | Logistic regression was close to boosted trees on most tasks in one ICU benchmark, but well behind them in a large general benchmark. Prof Sen named a linear probability model as the minimum [Call] |
| Group cross-validation folds by patient | [Research: strong] | Reporting guidelines say evaluation data should share no participants with training data |
| Repeated k-fold or bootstrap, not one random split | [Research: moderate] | Methods guidance advises against split-sample validation |
| Extra folds: forward in time (diabetes), one hospital left out (heart) | [Research: moderate] | Scores fell when models were tested on later years |
| Fit every preprocessing step inside each training fold | [Research: strong] | Preprocessing on all the data is a common, documented source of leakage |
| Compare process-only, patient-state-only, and full models | [Research: strong] | Tests, orders, and timing can carry clinicians' suspicion into the model |
| Screen single features and a hospital-only model | [Option] | Catches label copies and site shortcuts |
| No resampling, and no class weights if probabilities are shown | [Handbook], [Research: moderate] | Resampling distorted predicted risks without raising AUROC for logistic regression or XGBoost. The studies didn't test class weights, which rest on the Handbook |
| Native missing-value handling for boosted trees, per-fold imputation for logistic regression | [Research: moderate] | Native handling ranked best without bagging in a benchmark on health databases. For logistic regression, a side analysis found imputation with indicators worked best |
| Missing-value indicators | [Option] | They helped in benchmarks, but assume "missing" means the same at Stage 2 |
| Report AUROC, a calibration plot, a decision curve, and predicted risks by outcome, led by the benchmark's metric. Give confidence intervals, except for net benefit | [Research: strong], [Rubric] | Guidelines ask for discrimination, calibration, and clinical usefulness. A review advises against AUPRC and calls the Brier score not essential |
| Window summaries (first, last, min, max, mean, count), plus change and slope | [Research: moderate] | Min, max, mean, and count raised a logistic regression's AUROC in an ICU benchmark. The others were not tested there |
| Convert each variable to one unit | [Handbook], [Research: moderate] | Mapping item codes into shared concepts, each in one unit, made models far more stable through a record-system change |
| Time since the last measurement | [Option] | Evidence comes mainly from sequence models |
| Subgroup results with confidence intervals | [Research: strong] | Guidelines and Health Canada ask for them |
| Fairness constraints | [Option]. The cost is [Research: moderate] | They lowered performance within groups across several databases. A consensus statement neither endorses nor recommends them |
| An automatic run report that follows the reporting guidelines | [Research: strong] | Most published ML prediction models were at high risk of bias |

## 2. Model family

- **[Research: strong] Logistic regression holds its own.** A systematic review of 71 clinical studies found that machine learning did no better than logistic regression in comparisons at low risk of bias (difference in logit AUC 0.00, 95% CI −0.18 to 0.18, 145 comparisons). Machine learning looked better only in comparisons at high risk of bias (0.34, 0.20 to 0.47). 79% of the studies didn't address calibration (Christodoulou, J Clin Epidemiol 2019, reviewing studies from 2016 to 2017).
- **[Research: moderate] Logistic regression was close to boosted trees on most tasks in one ICU benchmark, but well behind them in a large general benchmark.**
  - Across 176 general tabular datasets, some of them clinical, gradient-boosted trees beat neural networks on average, often by a negligible margin. For about a third of the datasets, light tuning of one model gained more than choosing between boosted trees and neural networks. On a 98-dataset subset, logistic regression ranked 16th of 19 algorithms by accuracy, behind all three boosted-tree models (McElfresh, NeurIPS 2023).
  - In MIMIC-IV ICU data (52,045 stays), logistic regression, LightGBM, and a recurrent network were close on mortality (AUROC 86.1, 87.7, and 87.6). Results were similar in three other ICU databases. Sequence models led on kidney injury and sepsis. On kidney injury, logistic regression trailed LightGBM by 7 to 12 points in two of four databases. How the cohort was defined often mattered more than the model (YAIB, ICLR 2024).
- **[Handbook], [Call]:** Stage 1 is a classic binary model. Prof Sen said teams "can do some machine learning with logistic regressions or even linear probability models, which we recommend the way to go". Later he named a linear probability model as the minimum and said "Don't worry about logit or probits". He also said teams can run whatever models they want.
- **[Option]:** a linear probability model can predict below 0 or above 1, so it would need clipping or recalibration.
- **Can't leave HDN (repo rule):** models that carry training rows, such as k-nearest neighbours, SVM support vectors, or TabPFN. TabPFN reads the training rows at prediction time, so its fitted model keeps them, and its hosted version sends data to the vendor's servers (Nature 2025 paper and vendor documentation).

## 3. Leakage

**[Research: strong]** A survey of 22 papers across 17 fields found leakage in 294 papers (Kapoor and Narayanan, Patterns 2023). The PROBAST+AI tool asks whether leakage was avoided, whether every development step was repeated inside resampling, and whether predictors were available when the model would be used (BMJ 2025).

| Type | Documented case | Check |
|---|---|---|
| Same patient in training and evaluation | Of 62 papers reviewed, 45% split by record rather than by person. Across the papers that reported error, the median was 5.6% with record splits, against 13.0% with person splits (Saeb, GigaScience 2017, all from wearable, smartphone, and accelerometer studies) | Group folds by patient ID, and stop if a patient appears on both sides |
| Information from after the cut-off | PROBAST+AI's item on predictor timing | Stop if any feature comes from after the window ends |
| Clinicians' suspicion | At one US centre, the Epic sepsis model's AUROC was 0.87 overall, 0.62 using only predictions made before sepsis criteria were met, and 0.47 using only those made before clinicians had also recognized sepsis (Kamran, NEJM AI 2024, 77,582 hospitalizations). Models built from demographics, admission details, and first-day billing charges reached an in-hospital mortality AUROC of 0.89. A full-record model from a different study, on a different dataset, reached 0.95 (Beaulieu-Jones 2021). Whether a test was ordered was significantly associated with three-year survival for 233 of 272 tests (Agniel, BMJ 2018, 2005 to 2006 data) | Compare process-only, patient-state-only, and full models |
| Preprocessing on all the data | In 11 of 24 studies on one preterm-birth dataset, oversampling before splitting gave reported AUCs of 88.8 to 99.44, or accuracies of 83.0 to 97.1. Done correctly, AUC was 46.79 to 62.36 (Vandewiele, Artificial Intelligence in Medicine) | Fit every step inside a per-fold pipeline |
| Label proxies | A blood-pressure drug used to predict high blood pressure (cited by Kapoor and Narayanan) | Screen single-feature AUROC. If the model uses note features, keep diagnosis words such as "NSTEMI" out of them |
| Site shortcuts | Pneumonia X-ray models failed across hospitals (cited by Kapoor and Narayanan) | Fit a hospital-only model, and leave one hospital out |

## 4. Validation design

- **[Research: strong] No shared patients.** TRIPOD+AI says evaluation data should share no participants with the training data (BMJ 2024). Good Machine Learning Practice, from the FDA, Health Canada, and the UK's MHRA, asks developers to address dependence from "patient, data acquisition, and site factors" (2021). In the public GIM release, the same patient may appear in more than one split [Docs, pending HDN check].
- **[Research: moderate] Resample, don't split once.** Methods guidance says "split sample validation is generally advised against", and prefers bootstrapping, repeated k-fold, or cross-validation across centres (Collins, BMJ 2024).
- **[Research: moderate] Time matters.** In MIMIC-III, a random-forest mortality model scored an AUROC of 0.82 on random splits and 0.76 on average when tested on later years (Nestor, MLHC 2019, 21,877 stays). The public GIM release splits by date, and year and month were removed [Docs, pending HDN check]. So a forward-in-time check can only train on the training partition and test on the validation partition. Collins's guidance says temporal validation at the development stage "is rarely useful and should be avoided". It adds that checking whether performance changes over the study period is useful. So a forward-in-time fold belongs only as an extra check, not as the main estimate.
- **[Option]:** keep the organizers' validation set untouched until the end, or fold it into cross-validation.
- **Our own reasoning:** if some diabetes test patients also appear in training, as the public GIM docs allow, patient-grouped folds may score lower than the official test.

## 5. Missing data

- **[Research: strong] Missingness carries information in hospital data.** In MIMIC-III, over 80% of values were missing, and missing rates correlated with the labels (Che, Sci Rep 2018). Agniel's finding on test ordering above points the same way.
- **[Research: moderate] What worked in a benchmark.** Across 4 health databases and 13 tasks, boosted trees' built-in missing-value handling ranked best among methods without bagging. Bagged versions ranked higher but ran about 100 to 200 times slower on the largest data. Adding missing-value indicators improved every imputation method (Perez-Lebel, GigaScience 2022).
- **[Option] The Stage 2 catch.** A commentary with one synthetic example illustrated that a model with indicators depends on missingness behaving the same after deployment (Groenwold, Diagn Progn Res 2020). If the Stage 2 app reads model inputs from notes, "missing" will mean "not in the note".
- **scikit-learn detail (from its documentation):** if a feature was never missing in training, `HistGradientBoostingClassifier` sends missing values down the branch with more samples. So with this model, any feature that might be missing at Stage 2, for example because a note lacks it, should sometimes be missing in training too.

## 6. Imbalance, calibration, and metrics

- **[Handbook]:** avoid `class_weight="balanced"` if probabilities are shown, and watch calibration.
- **[Research: moderate] Rebalancing distorts risk.** In a case study of 3,369 patients with ovarian tumours, undersampling, oversampling, and SMOTE left AUROC at about 0.79 to 0.80, but moved the calibration intercept to −1.32 to −1.50, against 0.06 with no correction. In simulations with rarer outcomes, the distortion was far larger (van den Goorbergh, JAMIA 2022). A peer-reviewed simulation study of six algorithms, including XGBoost, found that corrections consistently overestimated risk, with one exception (Carriero, Stat Med 2025, read as its arXiv preprint).
- **[Option] Recalibration:** Platt scaling or isotonic regression, fitted on data kept apart from the test set (Huang, JAMIA 2020 tutorial).
- **[Research: strong] What to report.** TRIPOD+AI and PROBAST+AI ask for discrimination, calibration, and clinical usefulness. A review of 32 measures rates four as essential: AUROC, a calibration plot, net benefit from a decision curve, and the spread of predicted risks by outcome. It advises against AUPRC, and treats the Brier score as acceptable but not essential (Van Calster, Lancet Digital Health 2025, a viewpoint, read as its arXiv version). AUPRC was "not generally superior" under class imbalance (McDermott, NeurIPS 2024, abstract).

## 7. Window features

- **[Research: moderate] Summaries:** adding per-variable min, max, mean, and count raised a logistic regression's ICU mortality AUROC in all four databases of an ICU benchmark. Gains ranged from 1.5 to 5.9 points, with the largest in MIMIC-IV, from 80.2 to 86.1 (YAIB).
- **[Research: moderate] Trends:** the MI3 model used two troponin results and their rate of change, with an AUC of 0.963 in 7,998 validation patients (Than, Circulation 2019). Glucose variability and earlier lows were among the strongest predictors of inpatient hypoglycemia (Mathioudakis, JAMA Netw Open 2021, abstract).
- **[Research: moderate] Units:** mapping raw items to unit-harmonized clinical concepts cut the worst performance drop over time from 0.29 to 0.06 (Nestor). This fits the handbook's advice to train on raw SI units, or to export the exact scaler and unit conventions.
- **[Option]:**
  - time since the last measurement, whose evidence comes mainly from sequence models (Che)
  - tagging each feature as readable from a note or care-process-only, since only the first kind can be filled in if the Stage 2 app reads model inputs from notes

## 8. Subgroups and reporting

- **[Research: strong] Subgroups:** report performance, with uncertainty, for groups chosen in advance, and look for unexpected gaps. Sources: TRIPOD+AI, STANDING Together (Lancet Digital Health 2025, with input from over 350 people in 58 countries), Health Canada's guidance on machine-learning medical devices, and Good Machine Learning Practice. Health Canada's guidance asks for results for appropriate subgroups, including at relevant intersections, with sex, gender, race, and age among its examples. In one documented case, chest X-ray models under-diagnosed female, younger, Black, Hispanic, and Medicaid patients more often, and intersections fared worse (Seyyed-Kalantari, Nat Med 2021).
- **[Research: moderate] Fairness constraints** caused "nearly-universal degradation" of performance within groups (Pfohl, J Biomed Inform 2021, abstract and part of the full text).
- **[Research: strong] Reporting:** in a review of 152 ML prediction studies from 2018 and 2019, 87% of the 171 model analyses were at high risk of bias, often from too few events per predictor, poor handling of missing data, or unaddressed overfitting (Andaur Navarro, BMJ 2021). TRIPOD+AI's 27 items and PROBAST+AI's questions list what reviewers check. Kapoor and Narayanan's 21-question "model info sheet" is a template for a run report.

## Looked for and not found

- A cross-specialty review since 2019 that updates the logistic regression comparison. Single-area reviews exist. One on heart attack outcomes found machine learning had a higher C-index than conventional statistical models in 13 of 19 mortality studies, but 26 of 29 comparisons differed by less than 0.05, and most studies had sources of bias (Cho, Can J Cardiol 2021, abstract).
- A peer-reviewed estimate, in health records, of how much splitting by encounter instead of by patient inflates results

## Sources

"Abstract" means only the abstract was read. "Preprint" means not peer reviewed. "First part" means a long text was read up to the fetch tool's limit, which covered the main text.

- Christodoulou 2019: https://med.mahidol.ac.th/ceb/sites/default/files/public/pdf/Repository/1-s2.0-S0895435618310813-main.pdf
- McElfresh 2023 (first part): https://arxiv.org/html/2305.02997v4
- YAIB 2024 (first part): https://arxiv.org/pdf/2306.05109
- Kapoor and Narayanan 2023 (first part): https://pmc.ncbi.nlm.nih.gov/articles/PMC10499856
- PROBAST+AI 2025: https://ora.ox.ac.uk/objects/uuid:8b15c087-459b-43fa-ad03-1f66ed6ba370/files/s1g05fd94g
- TRIPOD+AI 2024: https://epub.ub.uni-muenchen.de/116670/1/bmj-2023-078378.full.pdf
- Saeb 2017: https://pmc.ncbi.nlm.nih.gov/articles/PMC5441397/
- Kamran 2024: https://par.nsf.gov/servlets/purl/10522981
- Beaulieu-Jones 2021: https://pmc.ncbi.nlm.nih.gov/articles/PMC8010071
- Agniel 2018: https://pmc.ncbi.nlm.nih.gov/articles/PMC5925441
- Vandewiele, oversampling before splitting (preprint version): https://arxiv.org/pdf/2001.06296v2
- Good Machine Learning Practice 2021: https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/good-machine-learning-practice-medical-device-development.html
- Collins 2024 (first part): https://pmc.ncbi.nlm.nih.gov/articles/PMC10772854
- Nestor 2019: https://ar5iv.labs.arxiv.org/html/1908.00690 (published in PMLR 106: https://proceedings.mlr.press/v106/nestor19a.html)
- Che 2018: https://pmc.ncbi.nlm.nih.gov/articles/PMC5904216
- Perez-Lebel 2022 (first part): https://pmc.ncbi.nlm.nih.gov/articles/PMC9012100
- Groenwold 2020: https://doi.org/10.1186/S41512-020-00077-0
- van den Goorbergh 2022: https://pmc.ncbi.nlm.nih.gov/articles/PMC9382395
- Carriero 2025, Stat Med (read as the arXiv preprint, first part): https://arxiv.org/html/2404.19494v1 (journal version: https://pmc.ncbi.nlm.nih.gov/articles/PMC11771573/)
- Huang 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7075534
- Van Calster, Lancet Digital Health 2025 (read as the arXiv version, first part): https://arxiv.org/pdf/2412.10288
- McDermott 2024 (abstract): https://arxiv.org/abs/2401.06091v4
- Than 2019: https://pmc.ncbi.nlm.nih.gov/articles/PMC6749969
- Mathioudakis 2021 (abstract): https://pesquisa.bvsalud.org/ses/resource/pt/mdl-33416883
- STANDING Together 2025 (first part): https://cronfa.swan.ac.uk/Record/cronfa68621/Download/68621__33229__2d70771f35904f9c979cdb14da62d05a.pdf
- Health Canada, pre-market guidance for machine-learning medical devices: https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/application-information/guidance-documents/pre-market-guidance-machine-learning-enabled-medical-devices.html
- Seyyed-Kalantari 2021: https://pmc.ncbi.nlm.nih.gov/articles/PMC8674135
- Pfohl 2021 (first part): https://pmc.ncbi.nlm.nih.gov/articles/PMC7871979
- Andaur Navarro 2021: https://pmc.ncbi.nlm.nih.gov/articles/PMC8527348
- scikit-learn documentation, ensembles: https://scikit-learn.org/stable/modules/ensemble.html
- TabPFN, Nature 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC11711098/
- TabPFN documentation, cached training data: https://docs.priorlabs.ai/capabilities/kv-cache
- Cho 2021 (abstract): https://pubmed.ncbi.nlm.nih.gov/33677098/
- The pneumonia X-ray and blood-pressure-drug cases are cited through Kapoor and Narayanan's text.
