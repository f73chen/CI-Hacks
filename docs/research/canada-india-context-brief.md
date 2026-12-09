# Canada-India Context Brief

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement and rubric may change what applies.

**Read sections 1 and 2 first (about 5 minutes). The rest is reference.**

Facts about both countries that bear on the event and the two tracks. Figures carry dates, because several change often. It doesn't recommend any feature. On the orientation call, the protocol briefing said the event isn't "a town hall or a political event", so the framing here is factual.

---

## 1. The setting

- **Prime Minister Modi's visit.** He visits Toronto on December 11 and Ottawa on December 12, 2026. The Canadian Prime Minister's Office (December 4 release) says the visit aims to deepen the strategic partnership, with cooperation in areas such as AI, defence, and energy.
- **Prime Minister Carney's visit to India, February 27 to March 2, 2026.** The leaders' joint statement describes a "renewed India–Canada Strategic Partnership". Areas named include trade, energy, critical minerals, defence, technology and AI, and talent.
- **Australia, Canada, and India.** The three governments agreed a technology and innovation partnership (ACITI) on November 22, 2025. The March 2026 joint statement welcomed the signing of an MOU on cooperation in technology and innovation. Australia's industry department describes the partnership as strengthening ties on AI and emerging technology.
- **Universities.** In a speech during the visit, Carney said McGill, U of T, and UBC would work across AI, health sciences, and digital architecture. These were among 13 new university partnerships.
- **The audience.** The event page says senior leaders from the AI and health sectors, the provincial government, and both national governments may attend the ceremony.

## 2. Key points

1. **Both diseases are major burdens in both countries** (section 3). The figures use different methods and years, so compare them with care.
2. **Studies in Ontario found higher diabetes risk and earlier onset in South Asian residents, and INTERHEART found earlier first heart attacks in South Asian countries.** Neither hackathon dataset records ethnicity.
3. **Both countries are building digital health infrastructure.** India runs national programmes such as ABDM, with about 964 million digital health IDs by August 2026 (registrations, not active use). Canada has a pan-Canadian interoperability roadmap built on FHIR standards.
4. **The privacy laws differ in kind.** Ontario's PHIPA is a provincial law for personal health information. India's DPDP Act is a national, general data protection law with no separate health category, and most of its duties start May 13, 2027.
5. **Health Canada's guidance for machine-learning medical devices** covers software that is a medical device. It asks for data that represent the intended population, including sex, gender, racial and ethnic groups, and age.
6. **Languages vary on both sides.** Among South Asian Canadians, the most common mother tongues after English are Punjabi, Urdu, Hindi, Tamil, and Gujarati. India has 22 scheduled languages. Translation models cover different subsets.
7. **Both governments have AI programmes.** Canada has a Minister of AI and Digital Innovation and an MOU with Cohere. India has the IndiaAI Mission and hosted the India-AI Impact Summit in February 2026.

## 3. The burden, side by side

| | Canada | India |
|---|---|---|
| Diabetes | 4.0 million diagnosed (10%). 11.9 million (30%) counting undiagnosed diabetes and prediabetes. Diabetes Canada model estimates, 2024 | 11.4% with diabetes and 15.3% with prediabetes (ICMR-INDIAB survey, data 2008 to 2020). Government sources put these at about 101 million and 136 million people |
| Heart disease | Second leading cause of death: 57,890 deaths in 2023 (Statistics Canada). About 63,200 first heart attacks in 2012/13 (PHAC) | Cardiovascular diseases caused an estimated 28.1% of deaths in 2016, and 53.4% of those deaths were in people under 70 (Global Burden of Disease, modelled) |
| After a heart attack | Women were about 30% more likely to die than men (age-standardized death rates, averaged over 2000/01 to 2012/13, PHAC) | Women were less likely to get angiography and PCI after ST-elevation MI. One-year mortality was 22% for women and 9% for men (NORIN-STEMI, two New Delhi hospitals, 2019 to 2020) |

## 4. South Asian risk: what the studies show

| Study | Finding | Population and limits |
|---|---|---|
| Chiu 2011 (Diabetes Care) | South Asian participants had 3.4 times the diabetes risk of white participants, after adjusting for age, sex, sociodemographic factors, and BMI. The diabetes rate seen at a BMI of 30 in white participants was reached at a BMI of 24 in South Asian participants | Ontario survey respondents, 1996 to 2005, linked to health records. 1,001 South Asian participants |
| Fazli 2019 (BMC Medicine) | South Asian immigrants aged 20 to 34 had the same prediabetes rate as Western European immigrants aged 35 to 49 | Ontario adults tested at one commercial lab, 2002 to 2011 |
| INTERHEART (Joshi 2007, JAMA) | Average age at first heart attack: 53.0 in five South Asian countries, 58.8 in other countries | 1,732 South Asian cases |

## 5. Health systems

**India** (1 crore = 10 million; 1 lakh = 100,000)

| Programme | Figure | As of |
|---|---|---|
| Ayushman Bharat Digital Mission (ABDM) | 96.43 crore (about 964 million) health IDs; over 110 crore (1.1 billion) linked health records; over 5.47 lakh (547,000) facilities and over 10.50 lakh (1.05 million) professionals registered | August 12, 2026 |
| National Health Claims Exchange | Uses FHIR R4 data bundles | Official implementation guide |
| National drug registry | Launched under ABDM | Around June 29, 2026 (news report) |
| e-Sanjeevani (telemedicine) | Over 50 crore (500 million) teleconsultations | Reported October 6, 2026 |
| PM-JAY (public health insurance) | 50 crore (500 million) Ayushman cards; nearly 40,000 hospitals | December 6, 2026 |
| Doctor-population ratio | 1 per 811 people, counting both allopathic and AYUSH practitioners and assuming 80% are available. An opinion piece questions counting AYUSH practitioners | March 27, 2026 |

**Canada**
- Publicly funded health care, run by each province and territory.
- **Interoperability:** Canada Health Infoway's Shared Pan-Canadian Interoperability Roadmap was endorsed in 2023 by the federal, provincial, and territorial governments, except Quebec. Its standards build on FHIR, including the CA Core+ profile set.
- Labs report in SI units, such as mmol/L for glucose and µmol/L for creatinine. The handbook asks teams to train on Canadian SI units, or to export the exact scaler and unit conventions.

## 6. Language

- **South Asian Canadians (2021 Census):** about 2.57 million people (7.1% of the population), the largest racialized group. Their most common mother tongues are English (36%), Punjabi (29%), Urdu (11%), Hindi (8%), Tamil (7%), and Gujarati (6%).
- **Spoken most often at home (2021 Census):** Mandarin (about 531,000 people) and Punjabi (about 520,000) are the two most common languages other than English and French.
- **India:** the Constitution's Eighth Schedule lists 22 languages. In the 2011 Census, 43.6% reported Hindi (a grouping that includes related mother tongues) and 8.0% reported Bengali, the next largest.
- **Translation models:**
  - Cohere's public docs page for `north-small-translate-1.0` lists Punjabi, Hindi, Urdu, Tamil, Bengali, and Telugu, but not Gujarati or Marathi.
  - Cohere's Command A Translate lists Hindi but not Punjabi, Urdu, Tamil, or Gujarati.
  - The handbook describes the event's `north-small-translate-1.0` as an experimental version, so coverage and quality at the event may differ.

## 7. Privacy and regulation

- **Ontario: PHIPA** (Personal Health Information Protection Act, 2004) governs personal health information.
- **India: DPDP Act 2023 and DPDP Rules (notified November 2025).**
  - Consent-manager provisions took effect November 13, 2026. Most duties start May 13, 2027.
  - The Act has no separate category for health or sensitive data.
  - The government can name "significant data fiduciaries", weighing factors such as the volume and sensitivity of the data. The Act doesn't name hospitals.
  - Medical emergencies are "legitimate uses" that don't need consent. The rest of the Act still applies.
- **Health Canada: pre-market guidance for machine learning-enabled medical devices** (first published February 2025; the page now shows April 1, 2026).
  - It covers software that is a medical device.
  - It's risk-based and expects good machine-learning practice.
  - It asks for data that reflect the intended population, including sex, gender, racial and ethnic groups, and age.
  - Manufacturers may submit a plan for how the model will change over time. This is optional.
- **ICMR (2023):** ethical guidelines for using AI in biomedical research and healthcare.
- **Hackathon rules (handbook):** no patient data leaves HDN. Only the trained model and feature schema are exported, and Stage 2 runs on synthetic notes.

## 8. Government AI priorities

- **Canada.**
  - Evan Solomon became Minister of AI and Digital Innovation on May 13, 2025, the first minister in this portfolio.
  - On August 19, 2025, he and Joël Lightbound (Minister of Government Transformation, Public Works and Procurement) signed an MOU with Cohere to explore using AI across the Government of Canada. BetaKit reported the MOU as non-binding.
- **India.**
  - The IndiaAI Mission was approved in March 2024 with ₹10,371.92 crore. A 2025 government backgrounder describes it as running over five years and names healthcare as an application sector.
  - India hosted the India-AI Impact Summit at Bharat Mandapam, New Delhi, February 16 to 20, 2026.

## 9. Ways this context could show up (examples only)

None of these is recommended, and a project doesn't need any of them. Each has limits.
- **In the pitch only:** the burden figures in section 3, with their dates.
- **Units:** Canada reports glucose in mmol/L, and Indian guidelines use mg/dL.
- **Language:** patient or family text in other languages, limited by which languages a model covers and how well.
- **Guidelines:** citing guidance from more than one country, such as Diabetes Canada, ADA, RSSDI, CCS, or ESC. The handbook points teams to Canadian chapters.
- **Data standards:** FHIR underpins India's claims exchange and Canada's pan-Canadian interoperability work.
- **Subgroups:** reporting results by sex, age, income, or hospital, where the data has them. Neither dataset has ethnicity.

## 10. Handle with care

- Keep remarks non-political. The media training covered bridging lines for political or off-topic questions.
- Don't claim the model works better for South Asian patients, since neither dataset records ethnicity.
- South Asian (2.57 million, 2021 Census) isn't the same as Indian origin (over 1.8 million, per the December 2026 PMO release).
- Give India programme figures with their dates. They count registrations or cards, not use.
- A hackathon prototype isn't a regulated device, and Health Canada's guidance applies to medical devices.

## 11. Questions for mentors and guests

1. What would a pilot in an Indian hospital need: data access, consent, and approvals?
2. Which languages matter most for patient materials in Toronto hospitals, and in India?
3. How do Canadian hospitals evaluate and approve AI tools today?
4. Which guidelines do Indian clinicians follow for hospital glucose management and suspected heart attack?

## Sources

"Abstract" means only the abstract or summary was available. "News" marks secondary reporting.

- Official: [the Cohere handbook](../official/cohere-technical-handbook.pdf) and the orientation call transcript (not in this repo)
- Prime Minister of Canada, Modi visit (December 4, 2026): https://www.pm.gc.ca/en/node/54738
- Carney visit to India:
  - https://www.pmindia.gov.in/en/news_updates/visit-of-the-prime-minister-of-canada-to-india
  - Joint statement, March 2, 2026: https://www.pm.gc.ca/en/news/statements/2026/03/02/joint-statement-prime-minister-carney-and-prime-minister-modi
  - Speech transcript: https://www.pm.gc.ca/en/node/52497
- Australia-Canada-India partnership:
  - https://www.pm.gc.ca/en/news/statements/2025/11/22/joint-statement-government-canada-government-australia-and-government
  - https://www.industry.gov.au/news/australia-canada-and-india-strengthen-ties-ai-and-emerging-tech
- Government of Canada and Cohere MOU: https://www.canada.ca/en/innovation-science-economic-development/news/2025/08/canada-partners-with-cohere-to-accelerate-world-leading-artificial-intelligence.html
- Evan Solomon's roles: https://www.ourcommons.ca/members/en/evan-solomon(123229)/roles
- BetaKit on the MOU (news): https://betakit.com/feds-sign-new-agreement-with-cohere-to-explore-ai-uses-within-government-services/
- IndiaAI Mission: https://pib.gov.in/PressReleasePage.aspx?PRID=2012355 and https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/oct/doc20251015666901.pdf
- India-AI Impact Summit: https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/feb/doc2026210784401.pdf
- Statistics Canada, South Asian populations and languages (2021 Census):
  - https://www150.statcan.gc.ca/n1/pub/89-657-x/89-657-x2025007-eng.htm
  - https://www150.statcan.gc.ca/daily-quotidien/220817/dq220817a-eng.htm
- Chiu et al., Diabetes Care 2011: https://pmc.ncbi.nlm.nih.gov/articles/PMC3142051
- Fazli et al., BMC Medicine 2019: https://pmc.ncbi.nlm.nih.gov/articles/PMC6533737
- Joshi et al., INTERHEART South Asia, JAMA 2007 (abstract): https://pubmed.ncbi.nlm.nih.gov/17227980/
- India State-Level Disease Burden Initiative, cardiovascular diseases, Lancet Global Health 2018 (summary): https://www.healthdata.org/research-article/changing-patterns-cardiovascular-diseases-and-their-risk-factors-states-india
- ICMR-INDIAB (abstract): https://researcher.manipal.edu/en/publications/metabolic-non-communicable-disease-health-report-of-india-the-icm/ and government figures: https://pib.gov.in/PressReleasePage.aspx?PRID=2084144
- Diabetes Canada 2024 backgrounder: https://www.diabetes.ca/research-(1)/advocacy-reports/national-and-provincial-backgrounders/diabetes-in-canada
- Statistics Canada, leading causes of death, 2023: https://www150.statcan.gc.ca/n1/daily-quotidien/250305/t001a-eng.htm
- PHAC, Heart Disease in Canada fact sheet (archived, 2017): https://www.canada.ca/en/public-health/services/publications/diseases-conditions/heart-disease-canada-fact-sheet.html
- NORIN-STEMI sex differences: https://pmc.ncbi.nlm.nih.gov/articles/PMC10308105
- ABDM factsheet (August 2026): https://pib.gov.in/FactsheetDetails.aspx?Id=150834
- Claims exchange FHIR guide: https://nrces.in/ndhm/fhir/r4/hcx-profile.html
- Canada's interoperability roadmap:
  - Health Canada, May 29, 2023: https://www.canada.ca/en/health-canada/news/2023/05/advancing-on-our-shared-priority-of-connecting-you-to-modern-health-care.html
  - CA Core+ FHIR profiles (Canada Health Infoway): https://infoscribe.infoway-inforoute.ca/x/SgIkDg
- National drug registry (news): https://www.digitalhealthnews.com/india-launches-national-drug-registry-under-abdm-bringing-standardized-medicine-information-nationwide
- e-Sanjeevani (All India Radio): https://newsonair.gov.in/esanjeevani-achieves-milestone-of-50-cr-teleconsultations-from-across-the-country/
- PM-JAY (All India Radio): https://newsonair.gov.in/ab-pm-jay-achieves-historic-milestone-of-50-crore-ayushman-cards-reinforcing-indias-commitment-to-universal-health-coverage/
- Doctor-population ratio: https://pib.gov.in/PressReleasePage.aspx?PRID=2245966, and the opinion piece: https://www.theindiaforum.in/sites/default/files/article_pdf/2025/08/15/1845-1755235675.pdf
- DPDP Rules: https://pib.gov.in/PressReleasePage.aspx?PRID=2190655, the Act: https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf, and SCC Online (news): https://www.scconline.com/blog/post/2025/11/14/meity-notified-digital-personal-data-protection-rules-2025/
- Health Canada, pre-market guidance for machine learning-enabled medical devices: https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/application-information/guidance-documents/pre-market-guidance-machine-learning-enabled-medical-devices.html
- ICMR ethical guidelines for AI in healthcare: https://www.icmr.gov.in/ethical-guidelines-for-application-of-artificial-intelligence-in-biomedical-research-and-healthcare
- Eighth Schedule languages: https://education.gov.in/sites/upload_files/mhrd/files/upload_document/EIGHTH-SCHEDULE.pdf
- 2011 Census mother tongues (news): https://www.thequint.com/news/india/dravidian-languages-lose-mother-tongue-share-to-hindi
- Ontario PHIPA: https://www.ontario.ca/laws/statute/04p03
- Cohere translation models: https://docs.cohere.com/docs/north-small-translate-1.0 and https://docs.cohere.com/docs/command-a-translate
