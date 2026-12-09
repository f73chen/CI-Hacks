# Clinical UI/UX Evidence

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement and rubric may change what applies.

**Read sections 1 and 3 first (about 5 minutes). The rest is reference.**

What the evidence says about making clinical decision tools usable and adopted, for designing the Stage 2 app. Each principle comes with options rather than a single design. Strength is strong, moderate, or limited.

---

## 1. Principles

| # | Principle | Evidence | Strength | Options for the prototype |
|---|---|---|---|---|
| 1 | **Recommend an action inside the workflow, at the moment of decision** | Decision support improved practice in 30 of 32 systems that were automatic, in the workflow, timely, and recommended an action (review of 70 studies, 2005). Across trials, decision support raised adherence by 5.8 points on average (meta-analysis, 2020) | Strong | Show the output inside the note or order view. Offer accept, edit, or override |
| 2 | **Keep typing, time, and training to a minimum (ease of learning)** | Automatic provision was the strongest predictor of success (2005 review). Expert advice says more required fields mean less use (2003, opinion). Clinicians spent a median of 8 seconds on an alert (2016). Training quality best predicted how clinicians rated their EHR experience (2019, observational) | Moderate | Pre-fill inputs from the note for the user to confirm. Replace training with a three-line card saying what the tool is for and what it isn't for |
| 3 | **Interrupt rarely, and tier by severity** | Clinicians override 46 to 96% of alerts (systematic review). Tiering by severity raised acceptance (29% vs 10%). Each extra advisory per visit cut acceptance by 30%. Passive-only alerts had no effect in an RCT. Hard stops sometimes delayed care | Strong | Use at most one interruptive tier, and make the rest passive. Alert text should state the hazard, the action, and the consequence |
| 4 | **Send the output to someone with time and authority to act** | The CDS "Five Rights": the right information, people, channels, formats, and points in the workflow. Remote nurses screening alerts was linked to lower mortality (adjusted RR 0.84). Nurses ran Sepsis Watch. CHARTwatch paged physicians and charge nurses, with a set response | Moderate | Name the recipient and the expected response, such as "reassess within 1 hour". Optionally add a ward view for a nurse or pharmacist |
| 5 | **Measure usability with standard tools** | NIST's EHR usability guidance measures task success, errors, time, and clicks. The System Usability Scale (SUS) averages about 70. Physicians rate their EHRs 45.9, and each point higher was linked to 3% lower odds of burnout. NASA-TLX measures workload | Moderate | Test with 3 to 5 clinicians or mentors. Report time, clicks, errors, and SUS |
| 6 | **Keep explanations short, clinical, and sourced** | In interviews, clinicians wanted the patient-level drivers and the certainty, not lists of similar cases. Explanations raised trust in 5 of 10 studies, and long ones were skipped (systematic review). In an RCT with 457 clinicians, explanations didn't offset a biased model | Moderate | Show the top three drivers, each cited to the note or a guideline |
| 7 | **Design against automation bias** | Wrong advice raised the risk of error (RR 1.26, systematic review). Less prominent advice, confidence shown for each case, and information rather than commands all helped. With wrong AI, novice readers' accuracy fell from about 80% to under 20% (press release). Making a provisional call before seeing the AI reduced agreement with the AI, at no time cost (abstract) | Strong | Options: ask for the clinician's own estimate first, use "consider" wording, and show disagreement clearly |
| 8 | **Show uncertainty, limits, and missing data, and keep humans in charge** | Health Canada: users should see the basis for recommendations, labelling should state uncertainty and known failure modes, and risk analysis should consider automation bias and alarm fatigue. ICMR: humans should keep complete control | Limited (guidance) | A model card with AUROC and calibration. Flag inputs that were imputed. Say "insufficient data" instead of guessing |
| 9 | **Show risk as an absolute percentage, a frequency, and a picture** | Clinicians overestimate post-test probability. With frequencies plus graphics, 73% answered correctly, against 23% with probabilities (systematic review). Absolute estimates improved accuracy by 27.4 points, and relative categories didn't (RCT). For patients, visual aids and absolute risks help, while "number needed to treat" hurts. People overestimate "common" by about 35 points | Moderate to strong | For example, "18% (18 in 100 similar patients)" with an icon array. Use low, medium, and high only as secondary labels, with their cut-offs shown |
| 10 | **Use plain language and checked translations** | Decision support that also advised patients succeeded more often (OR 2.77). Patient materials should aim for grade 6 or lower; one review found an average of grade 10.5. AHRQ says readability formulas can mislead and recommends its PEMAT tool. Clinically important errors from AI vs professional translation were 7% vs 7% for Spanish, 52% vs 20% for Chinese, and 92% vs 13% for Somali (2025). No evidence was found for Indian languages | Moderate | Write patient text at grade 6 or lower and check it with PEMAT. Label translations "not clinically reviewed" until someone checks them |
| 11 | **Check the model and size the alert load before launch** | A widely used sepsis model had an AUROC of 0.63, against 0.76 to 0.83 reported by its developer. It missed 67% of cases and alerted on 18% of stays. Sepsis Watch targeted no more than 4 high-risk alerts per hour per nurse. CHARTwatch set its threshold at a 30% PPV | Moderate | A threshold slider showing PPV, sensitivity, and alerts per ward-day |

## 2. Interface types

| Type | Evidence on adoption and outcomes | Strength |
|---|---|---|
| Worklist with nudges | In a stepped-wedge RCT, machine-learning high-risk lists plus peer comparison and text nudges raised serious-illness conversations from 3.6% to 15.2% | Moderate |
| Form or calculator | Manual tools underperform automatic ones, and more fields mean less use | Moderate |
| Dashboard | A review of 11 studies found some gains, such as ventilator pneumonia falling from 15.2 to 9.3 per 1,000 days. One dashboard had no effect because many clinicians didn't use it | Limited |
| Inbox | System messages made up about half of clinicians' inboxes, and above-average volume was linked to 40% higher odds of burnout | Limited |
| Chat for clinicians | In an RCT with 50 physicians, GPT-4 access didn't improve diagnostic reasoning (76% vs 74%). The LLM alone scored 92% | Limited |
| Chat for patients | In an RCT with 1,298 adults, people using LLMs identified relevant conditions in under 34.5% of cases. The LLMs alone did so in 94.9% | Moderate |
| Voice assistant | 29% of the actions people reported taking on voice assistants' medical advice could have caused harm | Limited |
| Ambient scribe | In an RCT with 238 physicians, one product cut note time by 9.5% and the other didn't, with occasional inaccuracies. An Ontario evaluation found documentation time fell 69.5% in simulation, with omissions, and the tool did worse with accents | Moderate |
| Patient text and voice messages, India | An interactive voice RCT with 5,095 women raised contraception use (RR 1.12) but didn't change breastfeeding, and 44% changed SIM cards. In a WhatsApp study, 93.2% of messages were read, and AI-personalized messages did no better than static ones. 33% of women had used the internet | Moderate |
| Patient text messages and portals, Canada and elsewhere | SMS reminders raised appointment attendance (RR 1.14, Cochrane). 51% of Canadians accessed electronic health information in 2023 | Moderate |

## 3. Demo-ready checklist

- One user, one moment, and one action, shown in the decision view (principles 1 and 4).
- No typing: inputs pre-filled from the note, with missing or imputed values flagged (2 and 8).
- At most one interruptive element, with no repeats and no hard stops (3).
- Risk as an absolute percentage, "N in 100", and an icon array (9).
- Three cited drivers, with more detail on demand (6).
- Optionally, "your estimate first", with confidence shown (7).
- A model card with PPV and alerts per ward-day (11).
- An override with a one-tap reason. Asking for reasons was linked to greater success (OR 11.2, 2013 review).
- Patient text at grade 6 or lower, and translations labelled (10).
- A quick test with five clinicians or mentors, measuring time, clicks, errors, and SUS (5).

## 4. Gaps

- **Where the evidence comes from:** most decision-support evidence is rule-based, US-based, and from before 2015. No head-to-head comparison of interface types was found.
- **Explanations and uncertainty:** evidence on explanations comes mostly from vignettes, and no prospective trial of uncertainty displays was found.
- **Missing settings:** nothing was found on AI translation into Indian languages or Canadian French, on decision-support usability in Indian hospitals, or on training time vs adoption.
- **Not read:** ISO 9241-11, IEC 62366-1, and the original Five Rights guide.

## Sources

"Abstract" means only the abstract was read. "Press release" means a news summary of the study.

1. Kawamoto et al., features of successful decision support, BMJ 2005: https://pmc.ncbi.nlm.nih.gov/articles/PMC555881
2. Kwan et al., decision support meta-analysis, BMJ 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7495041
3. Bates et al., Ten Commandments for effective decision support, 2003: https://pmc.ncbi.nlm.nih.gov/articles/PMC264429
4. McDaniel et al., time spent on alerts, 2016: https://pmc.ncbi.nlm.nih.gov/articles/PMC4954613
5. Longhurst et al., training and EHR experience, 2019: https://pmc.ncbi.nlm.nih.gov/articles/PMC6520075
6. Poly et al., alert override rates, systematic review, 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7400042/
7. Paterno et al., tiered alerts, 2009: https://pmc.ncbi.nlm.nih.gov/articles/PMC2605599
8. Ancker et al., alert volume and acceptance, 2017: https://pmc.ncbi.nlm.nih.gov/articles/PMC5387195
9. Lo et al., passive alerts RCT, 2009: https://pmc.ncbi.nlm.nih.gov/articles/PMC2605597
10. Powers et al., hard-stop alerts, 2018: https://pmc.ncbi.nlm.nih.gov/articles/PMC6915824
11. Phansalkar et al., human factors principles for alerts, 2010: https://pmc.ncbi.nlm.nih.gov/articles/PMC2995688
12. HealthIT.gov, CDS Five Rights tip sheet: https://www.healthit.gov/sites/default/files/clinicaldecisionsupport_tipsheet.pdf
13. Escobar et al., remote nurse screening of alerts, 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7787261
14. Sendak et al., Sepsis Watch, 2020: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7391165/
15. Verma et al., CHARTwatch, CMAJ 2024: https://www.cmaj.ca/custom-print/115814
16. NIST IR 7804, EHR usability testing, 2012: https://nvlpubs.nist.gov/nistpubs/ir/2012/NIST.IR.7804.pdf
17. Bangor et al., SUS scores, 2009: https://uxpajournal.org/wp-content/uploads/sites/7/pdf/JUS_Bangor_May2009.pdf
18. Melnick et al., EHR usability and burnout, 2020: https://www.ehidc.org/sites/default/files/resources/files/The%20association%20between%20perceived%20electronic%20health%20record%20usability%20and%20professional%20burnout%20among%20us%20physicians.pdf
19. Said et al., NASA-TLX validation, 2020: https://jmir.org/2020/9/e19472
20. Tonekaboni et al., what clinicians want from explanations, 2019: https://arxiv.org/pdf/1905.05134
21. Rosenbacke et al., explanations and trust, systematic review, 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11561425/
22. Jabbour et al., explanations and biased AI, RCT, JAMA 2023: https://pmc.ncbi.nlm.nih.gov/articles/PMC10731487
23. Goddard et al., automation bias, systematic review, 2012: https://pmc.ncbi.nlm.nih.gov/articles/PMC3240751
24. RSNA press release on automation bias in mammography, 2023: https://www.rsna.org/news/2023/may/ai-bias-may-impair-accuracy
25. Fogliato et al., provisional reads before AI (abstract), 2022: https://arxiv.org/abs/2205.09696v1
26. Health Canada, Software as a Medical Device guidance: https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/application-information/guidance-documents/software-medical-device-guidance-document.html
27. Health Canada, pre-market guidance for machine learning-enabled medical devices: https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/application-information/guidance-documents/pre-market-guidance-machine-learning-enabled-medical-devices.html
28. ICMR ethical guidelines for AI in healthcare, 2023: https://www.icmr.gov.in/icmrobject/custom_data/pdf/Ethical-guidelines/Ethical_Guidelines_AI_Healthcare_2023.pdf
29. Whiting et al., communicating test accuracy, systematic review, 2015: https://pmc.ncbi.nlm.nih.gov/articles/PMC4521525
30. Parikh et al., absolute risk estimates RCT, 2025: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12233153/
31. Zipkin et al., risk communication for patients, systematic review, 2014 (abstract): https://hcp.hms.harvard.edu/publication/evidence-based-risk-communication-systematic-review
32. Trevena et al., presenting probabilities, 2013: https://pmc.ncbi.nlm.nih.gov/articles/PMC4045391
33. Büchter et al., verbal risk descriptors, meta-analysis, 2014: https://pmc.ncbi.nlm.nih.gov/articles/PMC4153005
34. Roshanov et al., features of effective decision support, 2013 (abstract): https://www.epistemonikos.org/en/documents/ec3564c605547dc948162819f7bc1c1a545956ec
35. Abdullah et al., readability of patient materials, 2022: https://pmc.ncbi.nlm.nih.gov/articles/PMC9210373/
36. AHRQ, PEMAT: https://www.ahrq.gov/health-literacy/patient-education/pemat1.html
37. Martos et al., AI vs professional translation, JAMA Network Open 2025: https://jamanetwork.com/journals/jamanetworkopen/fullarticle/2839035
38. Wong et al., external validation of a sepsis model, 2021: https://pmc.ncbi.nlm.nih.gov/articles/PMC8218233
39. Dowding et al., clinical dashboards review, 2015: https://eprints.whiterose.ac.uk/id/eprint/84905/3/Dowding%20et%20al%20Dashboards%20Review%20FINAL-EDITED%20Sept%20CLEAN.pdf
40. Manz et al., nudges for serious-illness conversations, stepped-wedge RCT, 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7563672/
41. Tai-Seale et al., inbox messages and burnout, 2019 (abstract): https://www.sutterhealth.org/research/publications/md-wellbeing-in-basket-messages-from-ehr-algorithms
42. Goh et al., GPT-4 and diagnostic reasoning RCT, 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11519755/
43. Bean et al., LLMs used by the public, RCT, 2026: https://pmc.ncbi.nlm.nih.gov/articles/PMC12920132/
44. Bickmore et al., voice assistants and medical advice, 2018: https://pmc.ncbi.nlm.nih.gov/articles/PMC6231817
45. Ambient scribe RCT, NEJM AI 2025 (abstract): https://pubmed.ncbi.nlm.nih.gov/41497288/
46. OntarioMD, AI scribe evaluation, 2024: https://www.ontariomd.ca/Documents/AI%20Scribe/AI%20Scribe%20Evaluation_Final%20Report_vf.pdf
47. LeFevre et al., interactive voice messages RCT in India, 2022: https://pmc.ncbi.nlm.nih.gov/articles/PMC9288869/
48. Chadwick et al., WhatsApp health messages, 2025: https://www.jmir.org/2025/1/e79283
49. Chandra et al., internet use among women in India, 2024: https://link.springer.com/content/pdf/10.1186/s44247-024-00090-z.pdf
50. Cochrane, SMS reminders for appointments, 2013 (abstract): https://www.cochrane.org/evidence/CD007458
51. Statistics Canada, access to electronic health information, 2024: https://www.statcan.gc.ca/o1/en/plus/5456-just-over-half-canadians-report-accessing-electronic-health-information-past-12-months
