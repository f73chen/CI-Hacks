# What to present

Points to say in the pitch that the demo does not show. Add to this as the team agrees more.

## Intake versus admitted (say it; not built)

- The tool is used when the decision to admit is made. Mrs. Gupta may still be in the emergency department, so the doctor's screen shows no bed.
- What exists today: the doctor signs the plan at admission. The ward's nurse list and the bedside card pick it up once she has a bed.
- What the demo shows: for a patient above the extra-check cut-off, the risk card highlights "Prioritise her admission" with how many times the average risk she is. Say plainly that this line is a prototype of the intake idea. For a real patient who is already admitted it would not appear, because the admission decision is already made.
- What we would build next: an intake step. The same score, compared with the other patients waiting, could flag who needs a monitored bed or a first glucose check soonest. When a bed is assigned, the signed plan follows her to that ward's nurse list.
- Be careful with one claim: the model was trained only on patients who were admitted. It can rank patients who are being admitted. It cannot say who should be admitted, and we should not say it can. That would need data on patients who were sent home.

## Golden tests for guideline search (say it; not built yet)

A golden test is a question with a known right answer, written down before the system is run. For us: a patient situation, the guideline passage a clinician says applies, and the action that follows from it.

- Why we need them: the AI's suggestion is only as good as the passages search hands it. In our Dec 9 practice run, search dropped the passage that answered one question most directly, and a wrong passage still comes back looking confident.
- What exists today: checks on the AI's answer, in code. A suggestion must cite a passage that search returned, a dose must be written in the cited passage, and insulin never gets Hold or an amount. Unit tests cover these checks with made-up passages. They do not test whether search finds the right passage in the real chapters.
- What a golden set would hold: about 20 to 30 cases agreed with a clinician. Each has a medicine, a kidney level and an eating status; the passage that must be retrieved (for example Chapter 13 Table 2, metformin at eGFR 15 to 19); and the expected action (change dose to at most 500 mg a day). Mrs. Gupta's four medicines would be the first four cases.
- What we would measure: how often the right passage is in the top results, how often the suggested action matches, and how often a cited passage really supports the claim. Each case is run several times, because one passing run hides failures.
- How we would use it: rerun the set whenever the chapters, the index, the prompt or the model changes, and before switching from Groq to Cohere. A drop blocks the change.
- Do not say the system has been validated this way. Say it is the next step, and that the dose-table fallback and the doctor's signature are the safety net until then.

## Doctor view: connecting to the medication ordering screen (say it; not built)

- What a clinician told us: hospitals usually already have a medication ordering screen, where the admitting doctor reviews the home medicines and enters the hospital orders.
- What exists today: our doctor view is a separate page. The doctor reads the suggestions, chooses hold, change dose or continue for each medicine, and signs. Nothing is ordered; the signed plan only feeds our nurse and patient views.
- What we would build next: put the suggestions inside that ordering screen. Each home medicine's row would show the suggested action, the reason and the guideline source next to the order the doctor is about to place, so there is no second screen and no retyping.
- Say plainly that this integration is future work. We have not connected to any hospital system, and the tool never places or changes an order by itself: the doctor still decides and signs.
