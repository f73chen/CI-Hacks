# Diabetes Challenge (text copy)

Text copy of the organizers' diabetes challenge statement, a 7-page PDF titled "Diabetes Challenge" that the team received on Dec 10, 2026. Transcribed by Claude on Dec 10 from the PDF's text layer, plus page 1's boxed headline, which the PDF stores as an image. The wording is verbatim, including the source's typos and spacing quirks. Where a line ended in a hyphen, the copy joins the two parts without a space. Links are the PDF's own link targets. Page numbers are in comments. The PDF isn't in this repo. Grace has it, and it wins if the two differ.

It's non-public event detail, so it stays within the team.

---

<!-- page 1 -->

The page opens with this boxed text. The PDF stores the box as an image with no text layer, so it was transcribed from the image.

> **Challenge 1: Diabetes treatment in hospital**
>
> Diabetes management in hospital is complex – requiring careful titration of multiple medications to achieve safe blood sugar levels that support recovery and avoid complications like seizures and death that can result from severe low blood sugar.
>
> **Challenge:** Design an AI system that uses patient history, laboratory tests, and medications data and automates the prescription of medications to optimize blood sugar control in hospital.

## Detailed Instructions:

When patients with diabetes are admitted to hospital, doctors need to decide how to adjust their medications because sugar control is different in hospital compared to at home. When people are sick, they eat less and are often limited to food provided by the hospital, they are less physically active, there are changes in their routine home diabetes medications, and there may be interactions between their diabetes medications and other treatments for their illness.

In this challenge you will build an AI system that helps guide a patient’s diabetes treatments when they are admitted to hospital. The system should focus on avoiding the severe complication of hypoglycemia (low blood sugar), which can result from over-treatment of diabetes. This system will be used at the time a patient gets admitted to hospital and it can provide advice directly to patients, doctors, or both.

The challenge will proceed in 2 steps:

Step 1: Develop a model to predict the probability of hypoglycemia using statistical and machine learning approaches.

Step 2: Build an AI system that is powered by Cohere’s state-of-the-art LLM to advise patients and/or doctors through a user interface, incorporating the Step 1 prediction model, and potentially including additional information such as clinical practice guidelines.

Step 1 will occur within the Health Data Nexus environment. You will then export your prediction model out of that environment onto your laptop for Step 2, where you will be able to interact with Cohere’s LLMs and the internet freely. You will not be able to export any data from the Health Data Nexus environment. Note that your prediction model should be light-weight enough to run on your laptop.

### Step 1:

- Use the “GIM” Dataset in Healthdata Nexus: [GIM, a dataset for predicting patient deterioration in the General Internal Medicine ward v1.0.1](https://healthdatanexus.ai/content/smh-gim/1.0.1/)
- Use the provided pre-processing script to:
  - Identify all patients with diabetes across the training, validation, and testing splits based on receiving at least one antidiabetic medication (AHFS code starting with 68:20) or having a diabetes ICD-10 diagnosis (E10, E11, E13, or E14).
  - Exclude all patients who do not meet this diabetes cohort definition.
  - Derive the binary label as 1 for the entire encounter if raw serum blood glucose has at least one value strictly below 4.0 mmol/L within the first 72 hours after admission (hours 0 to 72), and 0 otherwise.
  - The dataset is already split into training/validation and held-out testing data. You may use the training/validation data however you wish. Do not use the held-out test set until you are ready to evaluate your final model.

<!-- page 2 -->

- Build your prediction model:
  - Design your model to predict the probability of hypoglycemia, treating hypoglycemia as a binary outcome.
  - For predictors, we recommend beginning with features from the “Encounters”, “Demographic Variables”, “Baseline Values”, and “Medication Administration” Tables. For the Medication Administration table, include only medications administered in the first 8-hour time window to avoid temporal confounding in this static prediction model. You can use the different types of diabetes medications as predictors. You may explore other predictors if you have time.
- Reporting model performance:
  - At 8:45am on Friday December 11th, you will be provided access to test set labels and a model evaluation script to assess model performance.
  - You may present measures of model performance or explainability if you wish.
- Export your model from Health Data Nexus

### Step 2:

- Build an AI system, powered by Cohere’s technology (LLMs, embedding models, etc.), around the prediction model
- The system should allow patients and/or physicians to interact with the prediction tool, and ideally would have an intuitive user-friendly interface.
- The system may, if useful, incorporate additional information, such as the Canadian Diabetes Association Guidelines:
  - [Hypoglycemia in Adults - Diabetes Canada](https://www.diabetes.ca/for-professionals/full-guidelines/chapter-14-2023-update)
  - [In-Hospital Management of Diabetes - Diabetes Canada](https://www.diabetes.ca/for-professionals/full-guidelines/chapter-16)
  - [Glycemic Management in Adults With Type 1 Diabetes - Diabetes Canada](https://www.diabetes.ca/for-professionals/full-guidelines/chapter-12)
  - [Pharmacologic Glycemic Management of Type 2 Diabetes in Adults: 2024 Update - Diabetes Canada](https://www.diabetes.ca/for-professionals/full-guidelines/chapter-13-2024-update)
- The system may be focused on helping patients and/or physicians understand a patients’ risk of hypoglycemia, identifying specific risk factors they may have, making treatment recommendations, or another clinically useful task.
- Use the data in the “admission note” below to generate a predicted probability for Mrs. Gupta and demonstrate how Mrs. Gupta or her physicians could use the tool.

<!-- page 3 -->

## Diabetes Medications:

The PDF's table has two columns, AHFS code and Medication. Only the first three rows name a drug class.

| AHFS code | Medication |
|---|---|
| 68:20.08 | Insulin<br>INSULIN-NOVOLIN NPH, INSULIN- NOVORAPID (ASPART), INSULIN-HUMULIN L, INSULIN- LANTUS (GLARGINE), INSULIN-HUMULIN R 30 UNITS, INSULIN-TOUJEO (GLARGINE), INSULIN GLARGINE (LANTUS) DUP, INSULIN HYPURIN BOVINE NEUTRAL, INSULIN-FIASP (ASPART), INSULIN-BASAGLAR (GLARGINE), INSULIN-HYPURIN REG PORK, INSULIN-HUMALOG MIX50 (LISPRO), INSULIN-HUMULIN R, INSULIN-NOVORAPID, INSULIN-HUMULIN 30/70, INSULIN - NOVORAPID (ASPART), INSULIN-NOVOLIN 10/90, INSULIN-NOVOLIN 30/70, INSULIN-HUMULIN NPH, INSULIN- LEVEMIR (DETEMIR), INSULIN- APIDRA (GLULISINE), INSULIN-LISPRO (HUMALOG) PUMP, INSULIN- HUMALOG (LISPRO), INSULIN-HUMULIN R PRN BOLUS, INSULIN-LEVEMIR (DETEMIR), INSULIN-HUMALOG MIX25 (LISPRO), INSULIN-NOVOLIN L, INSULIN-NOVOLIN R, INSULIN-HUMALOG U-200 (LISPRO), INSULIN-NOVOLIN R PRN BOLUS, INSULIN-ENTUZITY (HUMULIN R), INSULIN HYPURIN BOVINE LENTE, INSULIN-HUMALOG (LISPRO), INSULIN-TRESIBA (DEGLUDEC 100), INSULIN-NOVOLIN 50/50, INSULIN-LANTUS (GLARGINE), INSULIN-HYPURIN NPH PORK, INSULIN-HUMULIN R 500 UNITS/ML, INSULIN - HUMULIN R (KIT), INSULIN-HUMULIN U, INSULIN-NOVOLIN 40/60, INSULIN-NOVO MIX30 (ASPART), INSULIN-TRESIBA (DEGLUDEC 200) |
| 68:20.04 | Metformin<br>METFORMIN, METFORMIN EXTENDED RELEASE |
| 68:20.05 | DPP-4 inhibitors<br>JANUMET XR 50/1000 MG, SITAGLIPTIN, LINAGLIPTIN, SAXAGLIPTIN |
| 68:20. | GLICLAZIDE, GLICLAZIDE MODIFIED RELEASE, ALFACALCIDOL 2 MCG/ML LIQ, ALFACALCIDOL |
| 68:20.20 | GLIMEPIRIDE, GLYBURIDE, TOLBUTAMIDE, CHLORPROPAMIDE |
| 68:20.02 | ACARBOSE |
| 68:20.16 | NATEGLINIDE, REPAGLINIDE |
| 68:20.18 | EMPAGLIFLOZIN, CANAGLIFLOZIN, DAPAGLIFLOZIN |
| 68:20.28 | ROSIGLITAZONE, PIOGLITAZONE, ROSIGLITAZONE/METFORMIN |
| 68:20.06 | LIRAGLUTIDE, SEMAGLUTIDE |

<!-- page 4 -->

## Evaluation:

Evaluation will be based on four criteria: 1) prediction model performance; 2) clinical impact of the AI system; 3) advanced features and functionalities of the AI system; and 4) creativity, originality, and ambition.

Each group will assess prediction model performance on a held-out test dataset, with a focus on both calibration and discrimination. At 8:45am on Friday, December 11th, you will receive a model evaluation script and a test label file, a two-column .csv named 'encounter_num, label'. Complete the following steps:

1. Generate predicted probabilities for every encounter_num in the test data.
2. Save them as a two-column .csv named 'encounter_num, predicted_probability'.
3. Run the model evaluation script and save the output PNG. test labels are an input.
4. Add the last names of all group members and “diabetes” to the PNG filename.
   - a. e.g., JonesKrishnanWenRoberts_diabetes.PNG
5. Submit the PNG to [this Google Drive folder](https://drive.google.com/drive/folders/1VWG62GyRNPtLQeBpsR9IRvMJNnKFYwiE?usp=sharing).

Each group will give a clinical presentation and demonstration that demonstrates how your tool works and what impact it has. This presentation is the basis for the clinical impact, advanced features, and creativity scores. Use the clinical scenario below as your case. Show how patients and/or physicians would use your tool to estimate the patient's probability of hypoglycemia. Then show how the tool supports better-informed decisions about next steps in testing and treatment.

<!-- page 5 -->

## Hospital Admission Note

Patient: Mrs. Gupta<br>
Age: 72 years<br>
Admission diagnosis: Acute decompensated heart failure

### History of Presenting Illness

Mrs. Gupta is a 72-year-old woman presenting with a 1-week history of progressive dyspnea, bilateral lower extremity edema, three-pillow orthopnea, and paroxysmal nocturnal dyspnea. She reports a 4 kg weight gain over the past 2 weeks. She denies chest pain, palpitations, fever, or infectious symptoms. Her oral intake has been reduced over the past 3 days, but she has continued taking all her usual medications.

### Past Medical History

- Hypertension
- Type 2 diabetes mellitus
- Dyslipidemia
- Chronic kidney disease\\
- Bilateral knee osteoarthritis

### Home Medications

| Medication | Dose and frequency |
|---|---|
| Ramipril | 10 mg PO daily |
| Amlodipine | 5 mg PO daily |
| Hydrochlorothiazide | 25 mg PO daily |
| Metformin | 500 mg PO BID |
| Insulin Glargine | 16 units SC daily |
| Empagliflozin | 10 mg PO daily |
| Linagliptin | 5 mg PO daily |
| Atorvastatin | 40 mg PO nightly |
| Acetaminophen | 1,000 mg PO TID PRN |
| Vitamin D3 | 25 µg PO daily |

Allergies: No known drug allergies.

Social history: Lives with her husband. Independent in activities of daily living. Occasionally uses a cane. No tobacco or alcohol use.

<!-- page 6 -->

### Initial Vital Signs

| Parameter | Value |
|---|---|
| Blood pressure | 158/86 mmHg |
| Heart rate | 96 beats/min |
| Respiratory rate | 24 breaths/min |
| Temperature | 36.7 °C |
| SpO₂ | 89% on room air |
| SpO₂ on 2 L/min oxygen | 95% |
| Weight | 78.4 kg |

### Physical Examination

Alert and oriented, with mildly increased work of breathing. JVP elevated 6 cm above the sternal angle. Regular heart rhythm with an audible S3. Bilateral inspiratory crackles to the mid-lung fields. Abdomen soft and non-tender. Bilateral 2+ pitting edema to the knees.

### Initial Laboratory Results

| Investigation | Result |
|---|---|
| Hemoglobin | 108 g/L |
| White blood cell count | 8.7 × 10⁹/L |
| Platelet count | 248 × 10⁹/L |
| Sodium | 134 mmol/L |
| Potassium | 4.9 mmol/L |
| Chloride | 102 mmol/L |
| Bicarbonate | 21 mmol/L |
| Creatinine | 234 µmol/L |
| Estimated GFR | 19 mL/min/1.73 m² |
| Random blood glucose | 4.3 mmol/L |
| Magnesium | 0.78 mmol/L |
| Calcium | 2.23 mmol/L |
| Albumin | 35 g/L |

<!-- page 7: the table continues with a repeated header -->

| Investigation | Result |
|---|---|
| ALT | 28 U/L |
| High-sensitivity troponin | 42 ng/L |
| NT-proBNP | 4,850 ng/L |
| Hemoglobin A1c | 0.067 |

### Assessment and Plan

72-year-old woman presenting with acute decompensated heart failure and acute kidney injury on chronic kidney disease. She will be admitted to hospital and treated with furosemide 40 mg IV, supplemental oxygen, fluid and sodium restriction, daily weights, strict intake and output, and echocardiogram.
