# Diabetes product options

> Options for the team's huddle on Dec 10, after the mentors' advice. It isn't a decision, and only [DECISIONS.md](../../DECISIONS.md) records what the team agrees. The mentor notes aren't public, so keep this doc within the team.

## What shapes the options

- The demo shows Mrs. Gupta's probability of hypoglycemia, then how the tool "supports better-informed decisions about next steps in testing and treatment" [Docs] ([diabetes-challenge.md#evaluation](../official/diabetes-challenge.md#evaluation)).
- Page 1 asks for a system that "automates the prescription of medications". The detailed instructions say it advises patients and/or doctors at admission [Docs] ([diabetes-challenge.md#detailed-instructions](../official/diabetes-challenge.md#detailed-instructions)). Drafting orders for a physician to accept or edit fits both.
- Prediction is scored on the test set. Clinical impact, advanced features, and creativity are scored from the presentation [Docs]. The rubric scores four criteria from 1 to 5, and its third is "Use of Cohere" [Rubric] ([judging-rubric.md](../official/judging-rubric.md)).
- The mentors said to go beyond chat and hide the AI behind the product. Extra predictors should be easy to gather when a clinician sits down with a patient ([mentor-notes-dec10.md#what-the-mentors-said](mentor-notes-dec10.md#what-the-mentors-said)).
- A mentor said the product must work out of the box. One or two steps is fine, but ten is too many. Clinicians asked to answer questions get frustrated and do it themselves. Doctors also see the patient much less than nurses and caretakers do ([mentor-notes-dec10.md#simple-ui-or-lots-of-features](mentor-notes-dec10.md#simple-ui-or-lots-of-features)).
- Intensive care physician Michaël Chassé said clinicians don't know how a person with diabetes will react to hospital food and medication. Dose and prior food matter, and so do other conditions. A prescription is sometimes wrong because the doctor doesn't know the patient ([mentor-notes-dec10.md#pain-points-to-address](mentor-notes-dec10.md#pain-points-to-address)).

## The options

All three are [Option], and none is a chat box. Each drafts and advises, and a clinician decides. The physician types any dose the guideline chapters don't give, such as her lower glargine dose. That keeps one real choice with the physician. In one trial, physicians accepted 752 of 760 AI insulin suggestions ([direction-evidence.md#4](direction-evidence.md#4-automation-level-and-agency)). No option shows a what-if re-score as a drug's effect, since the model's drug inputs only show who got each drug.

### 1. The 3 a.m. Test

At admission the tool drafts Mrs. Gupta's diabetes orders and tests them against her first nights. The admitting physician reviews and edits the draft, then signs. The rehearsal and guideline search run behind the screen. The night nurses get if-then lines, and the family gets a plain card.

1. Code takes her home regimen as the first draft and replays four fixed scenarios against it. She eats a quarter of dinner with glargine due. No check comes before the 06:00 lab. A second basal dose comes too soon. Insulin is cut while empagliflozin continues.
2. Command A+ proposes a fix for each gap from a menu in code, and Embed and Rerank find its passage. The replay repeats until every scenario passes or hits a round limit.
3. If a gap turns on a fact nobody charted, code checks whether the answer could change an order. Only then does Command A+ ask Mrs. Gupta or her husband.
4. The physician reviews and signs, which releases four to six if-then lines for the night nurses and a family card with no doses.

Her risk tier sets how deep the rehearsal goes, such as how many nights get a 03:00 check. Scenarios are labelled "possible pathway, not a prediction". Passing one never lowers her number.

After her number, the demo shows the rehearsal that ran behind the screen. A nurse's voice says "She ate a quarter of her low-sodium dinner. Orders say give 16 units. Nothing tells me to check first." The card turns red until the draft lowers her glargine and adds checks with a hypoglycemia protocol. The physician types the dose and signs. A fictional night 2 shows the nurse using the signed line.

### 2. Ask Her First

At admission Mrs. Gupta or her husband answers a few plain questions on a tablet. She's short of breath, so he may answer most. Then the physician reviews the draft and signs.

1. Code lists the facts nobody has charted, such as her last glargine dose and her recent meals. It keeps only the questions whose best and worst answers lead to different orders. Models left to choose mostly asked nothing [Research] ([agent-design-evidence.md#4](agent-design-evidence.md#4-asking-for-missing-information)).
2. Command A+ words each question plainly, then reads the replies with quotes and follows up on vague ones. Language is asked, never guessed from her name.
3. Code updates the draft by rule and shows the answer behind each change. After sign-off the family gets a plain card.

Answers never change her number because the model never saw facts like these. They change the draft through rules, and the screen says "The number didn't change. The plan did."

After her number, her husband answers two questions (labelled role-play). She injected 16 units at 8 this morning. Last winter he found her sweaty and confused at night. Tonight's glargine turns amber as a second dose about 14 hours after her home one, and an overnight check appears.

### 3. The plain admission check

The admitting physician uses it in the same two steps at admission. Mrs. Gupta and her husband then get a plain view of what changes and why.

1. Rules in code propose an action for each diabetes drug. Embed and Rerank find the passage behind each one.
2. At most one question goes to Mrs. Gupta or her husband, such as when she last took glargine.
3. Code builds the draft orders and checks every number. Command A+ writes short cited reasons and the plain view.

Her number suggests how closely to monitor her but never picks a drug or a dose.

The demo shows her number and the cited draft. The draft holds metformin and keeps glargine at a lower dose the physician types. It adds checks before meals and at bedtime, with a hypoglycemia protocol ([diabetes-brief.md#3](diabetes-brief.md#3-clinical-background)).

## How they compare

| | The 3 a.m. Test | Ask Her First | Plain admission check |
|---|---|---|---|
| Prediction | 3 | 3 | 3 |
| Clinical impact | 4 | 4 to 5 | 4 |
| Use of Cohere | 4 to 5 | 4 | 4 |
| Creativity | 4 to 5 | 4 | 3 to 4 |
| Earlier total, out of 20 | 16 | 15 to 16 | 14 to 15 |
| Mentor advice | Rehearses her orders against hospital meals and insulin. Serves nurses and family | Gets her dose and meals from the people who know her | Simplest, but learns little beyond the note |
| Build risk, 3 hours tonight plus Friday morning | Highest. A mentor must check the scenarios. The replay can shrink to two at 10:30 Friday | Medium. A thin rule table leaves nothing to ask | Lowest |
| Demo risk | Medium. A misparsed order shows a false gap | Medium. Role-play can look scripted | Low to medium |

An earlier analysis for Grace (not in this repo) scored the 3 a.m. Test highest at about 16 of 20, mainly on creativity. AI reviewers gave those scores before the mentor advice, so treat them as rough. All three use the same Stage 1 model, so none needs extra HDN time. The options build on each other, so the team can drop back without losing work. The choice is the team's.

## Common ground

Every option needs these, so work on them can start before the choice.

- Command A+ quotes each fact from the note, and a units gate in code turns her A1c of 0.067 into 6.7%. Nothing is scored until every unit passes.
- A drug lookup in code uses the challenge's AHFS table, with her vitamin D3 mapped to no class [Docs] ([diabetes-challenge.md#diabetes-medications](../official/diabetes-challenge.md#diabetes-medications)).
- An honest number card gives her risk as N in 100 with an icon array and calibration for her band. It says what the label counts and what the model can't see. It also states its assumption about her drugs in hours 0 to 8.
- Code drops any cited guideline passage that doesn't name the same drug or test.
- Code owns every rule and checks every dose, since Command A+ said to continue metformin in 5 of 6 test answers against the excerpt it was given [Tested] ([cohere-api-tests.md#clinical-recommendation-requests](cohere-api-tests.md#clinical-recommendation-requests)).
- A clinician mentor checks every drug line before the demo.

## Open questions for the team

1. Which option, or which parts of each?
2. Who should it serve beyond the physician?
3. Should the draft hold empagliflozin or leave it to the physician? Diabetes Canada's chapter 13 also recommends SGLT2 inhibitors like it in heart failure, so a mentor should check.
4. Which clinician mentor checks the drug lines? No diabetes specialist is on the mentors sheet.
5. Should her card assume her home diabetes drugs for hours 0 to 8 until the organizers answer?
