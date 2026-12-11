/* Sample data for the mock-up. Replace each block as the real pieces land (see api.js).
   Numbers that the model has not produced yet are null and show as placeholders on screen. */
window.Fixtures = {
  noteText: "Hospital Admission Note\nPatient: Mrs. Gupta. Age: 72 years. Admission diagnosis: Acute decompensated heart failure.\n\nHistory of presenting illness\nMrs. Gupta is a 72-year-old woman presenting with a 1-week history of progressive dyspnea, bilateral lower extremity edema, three-pillow orthopnea, and paroxysmal nocturnal dyspnea. She reports a 4 kg weight gain over the past 2 weeks. She denies chest pain, palpitations, fever, or infectious symptoms. Her oral intake has been reduced over the past 3 days, but she has continued taking all her usual medications.\n\nPast medical history\nHypertension. Type 2 diabetes mellitus. Dyslipidemia. Chronic kidney disease. Bilateral knee osteoarthritis.\n\nHome medications\nRamipril 10 mg PO daily. Amlodipine 5 mg PO daily. Hydrochlorothiazide 25 mg PO daily. Metformin 500 mg PO BID. Insulin glargine 16 units SC daily. Empagliflozin 10 mg PO daily. Linagliptin 5 mg PO daily. Atorvastatin 40 mg PO nightly. Acetaminophen 1,000 mg PO TID PRN. Vitamin D3 25 mcg PO daily.\n\nAllergies: no known drug allergies.\nSocial history: lives with her husband. Independent in activities of daily living. Occasionally uses a cane. No tobacco or alcohol use.\n\nInitial vital signs\nBlood pressure 158/86 mmHg. Heart rate 96 beats/min. Respiratory rate 24 breaths/min. Temperature 36.7 C. SpO2 89% on room air, 95% on 2 L/min oxygen. Weight 78.4 kg.\n\nPhysical examination\nAlert and oriented, with mildly increased work of breathing. JVP elevated 6 cm above the sternal angle. Regular heart rhythm with an audible S3. Bilateral inspiratory crackles to the mid-lung fields. Abdomen soft and non-tender. Bilateral 2+ pitting edema to the knees.\n\nInitial laboratory results\nHemoglobin 108 g/L. White blood cell count 8.7 x10^9/L. Platelet count 248 x10^9/L. Sodium 134 mmol/L. Potassium 4.9 mmol/L. Chloride 102 mmol/L. Bicarbonate 21 mmol/L. Creatinine 234 umol/L. Estimated GFR 19 mL/min/1.73 m2. Random blood glucose 4.3 mmol/L. Magnesium 0.78 mmol/L. Calcium 2.23 mmol/L. Albumin 35 g/L. ALT 28 U/L. High-sensitivity troponin 42 ng/L. NT-proBNP 4,850 ng/L. Hemoglobin A1c 0.067.\n\nAssessment and plan\n72-year-old woman presenting with acute decompensated heart failure and acute kidney injury on chronic kidney disease. She will be admitted to hospital and treated with furosemide 40 mg IV, supplemental oxygen, fluid and sodium restriction, daily weights, strict intake and output, and echocardiogram.\n",

  // What extract_note() returns for the note above (issue C1).
  extract: {
    patient: { id: 'gupta', name: 'Mrs. Gupta', age: 72, bed: '4',
      summary: 'Acute heart failure. Kidney injury on chronic kidney disease. Type 2 diabetes.' },
    headline: 'Her kidneys are worse and she is eating less, but her diabetes doses have not changed.',
    inputs: { age: 72, sex: 'F', lab_glur: 4.3, lab_cr: 234, lab_urea: null, lab_alb: 35, lab_hgb: 108, lab_iwbcr: 8.7,
      lab_plt: 248, lab_na: 134, lab_k: 4.9, lab_cl: 102, lab_co2: 21, lab_mg: 0.78, lab_ca: 2.23, vital_spulse: 96,
      vital_sbpsystolic: 158, vital_srespirations: 24, vital_stemperature: 36.7, vital_so2saturation: 89,
      med_insulin: 1, med_sulfonylurea: 0 },
    home_meds: [
      { key: 'insulin_basal', drug: 'Insulin glargine', cls: 'insulin_basal', home_dose: '16 units once daily' },
      { key: 'metformin', drug: 'Metformin', cls: 'metformin', home_dose: '500 mg twice daily (1,000 mg a day)', daily_mg: 1000 },
      { key: 'empagliflozin', drug: 'Empagliflozin', cls: 'sglt2', home_dose: '10 mg once daily', daily_mg: 10 },
      { key: 'linagliptin', drug: 'Linagliptin', cls: 'dpp4', home_dose: '5 mg once daily', daily_mg: 5 }
    ],
    facts: { egfr: 19, aki: true, eating_less: true, acutely_ill: true, heart_failure: true, admission_glucose: 4.3,
      diabetes_type: 2, missing: ['urea'],
      to_confirm: [{ id: 'ch16_stop_non_insulin',
        question: 'Does the stop rule for non-insulin drugs apply to her?',
        intro: "Chapter 16 says to stop them with irregular eating or renal failure. I can't judge that. From her note:",
        note_quotes: ['"Her oral intake has been reduced over the past 3 days"',
                      '"acute kidney injury on chronic kidney disease" \u00b7 eGFR 19'] }] }
  },

  // What predict() returns (issues M2, M3). null = not run yet.
  risk: { probability: null, times_ward_average: null, tier: 'high',
    reasons: [{ label: 'Admission glucose 4.3, already close to low' }, { label: 'On insulin with creatinine 234' }, { label: null }],
    imputed: ['urea'], insulin_what_if: { continued: null, held: null } },

  // Invented, already-signed patients for the nurse list (issue X1). rank = position by risk, 1 is highest.
  ward: [
    { id: 'okafor', bed: '9', name: 'Mr. Okafor', tier: 'high', rank: 1, why: 'Insulin and gliclazide. Barely eating.', classes: ['insulin_basal', 'sulfonylurea'], signed: true, extra_checks: ['23:30', '02:30'] },
    { id: 'tremblay', bed: '2', name: 'Ms. Tremblay', tier: 'high', rank: 3, why: 'Type 1. Insulin restarted today.', classes: ['insulin_basal', 'insulin_other'], signed: true, extra_checks: ['23:30', '02:30'] },
    { id: 'chen', bed: '7', name: 'Mrs. Chen', tier: 'routine', rank: 4, why: 'Long-acting insulin. Fasting for surgery.', classes: ['insulin_basal'], signed: true, extra_checks: [] },
    { id: 'singh', bed: '11', name: 'Mr. Singh', tier: 'routine', rank: 5, why: 'Gliclazide.', classes: ['sulfonylurea'], signed: true, extra_checks: [] },
    { id: 'rossi', bed: '1', name: 'Mr. Rossi', tier: 'routine', rank: 6, why: 'Metformin only.', classes: ['metformin'], signed: true, extra_checks: [] }
  ],
  guptaOnWard: { rank: 2, why: 'On insulin. Kidneys worse. Eating less.' }
};
