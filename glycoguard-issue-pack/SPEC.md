# What the three views do

`mockup/` is the reference. Where this file and the mock-up disagree, the mock-up wins; fix this file.

## One plan, three views

1. The doctor pastes the admission note and presses one button.
2. The doctor reviews one page and signs. Nothing reaches the nurse or the patient before that.
3. The nurse list gains the patient, with the tier and the signed extra checks. It never shows the risk number.
4. The bedside card appears for the patient and family. It shows no number and no risk wording.
5. A symptom tap raises the patient's place in the nurse list. "Call my nurse" puts them at the top.
6. A reading of 3.9 or lower shows the nurse the low-sugar protocol and sends the doctor a review card.

## Doctor view

**Step 1.** A text box holding the note, a "Choose a PDF note" button and one button, "Read note and build plan". A chosen PDF is read by Cohere Parse (page pictures made in the browser by pdf.js, at most 4 pages); if Parse cannot answer, the PDF's own text is used. The text lands in the box for the doctor to check, and a line says which of the two read it. While it works the button reads "Reading the note…".

**Step 2, top to bottom:**
- Patient name, age, one-line summary. No bed: at admission she may not have one yet. A "View the note" button shows the note text.
- One dark headline sentence saying what changed.
- Risk card: probability, times the ward average (2.5%), up to three reasons, the risk with insulin continued and held (labelled as what similar patients showed), and any inputs missing from the note. Values not yet produced by the model show as bracketed placeholders.
- One question card, outlined until answered: "Does the stop rule for non-insulin drugs apply to her?", the lines quoted from the note, and two buttons, Yes and No.
- One row per home diabetes medicine: name, home dose, each passage with its source chip, a status line, and Hold, Reduce, Continue buttons. The suggested choice is preselected; the doctor can change it.
- Testing: a tick box for extra overnight checks (no times; the ward sets them), a tick box for the low-sugar protocol, the targets, and the review rule.
- Sign area: a hint saying what is missing, and the Sign button.

**Medicine rules (exact results are in `mockup/logic.js`, checked by `mockup/logic.test.js`):**

| Medicine | Question unanswered | Answer: yes, it applies | Answer: no |
|---|---|---|---|
| Insulin glargine | Reduce suggested. No Hold button. Empty dose box. | same | same |
| Metformin | Waiting | Hold suggested | Reduce to 500 mg a day suggested |
| Empagliflozin | Waiting | Both passages shown. Nothing preselected. "The chapters disagree. Your choice." | Continue suggested |
| Linagliptin | Waiting | Hold suggested | Continue suggested |

- Each suggestion is the AI's, made from retrieved guideline passages and checked in code: it must cite a retrieved passage, and a dose must be written in a cited passage. The row shows "AI suggests …", one sentence why, and the cited passages under Why, each with an "Open in the guideline" link that opens the chapter at that table, figure or passage. Hold, Change dose and Continue sit on one track with the chosen one filled in and a marker under the suggested one. When the AI and the dose table differ, the row says "Check this one" and what the table says. A line above the list says the suggestions are AI-made and need checking. Without the AI step the dose table below gives the suggestion.
- The kidney rule for each drug comes from Chapter 13, Table 2 at her eGFR band (15 to 19). Every drug and band of the table is typed in. An SGLT2 inhibitor also shows Figure 1 (heart failure) and Table 1 (when it is held).
- The stop rule comes from Chapter 16 and applies only after the doctor confirms it.
- Long-acting insulin is never offered Hold (Chapter 16).
- No insulin amount is ever suggested. Choosing "Change dose" opens a dose box for that medicine. It is empty unless the guideline table gives an amount (metformin: 500 mg a day), which is filled in and shown beside the box.
- A drug with no stored rule at this kidney level shows "No stored rule for this drug at this kidney level. Your choice."

**Sign is enabled only when** the question is answered, every medicine has a choice, and a reduced insulin has a dose typed in. The hint names the first thing missing:
"Answer the one question first." / "Choose what to do with N medicine(s)." / "Enter the new insulin dose." / "Everything is chosen. Ready to sign."

**After signing:** "Signed at 19:42". Changing any choice starts a draft; the signed plan stays in force until "Sign the changes".

**Since you signed:** once any event exists for the patient, a panel lists them with times. If a reading of 3.9 or lower exists it also shows "Needs your review" with the question "Was it easily explained?" and two buttons. "Yes, no change" records the answer. "No, reopen her medicines" starts a draft.

## Nurse view

- Header with the ward, the shift and a clock. A "sample ward" notice.
- Tiles: extra checks ordered tonight, checks added by nurses, nurses on shift (plus and minus), how the list works.
- Only signed plans are listed.
- **Order:** 1) a call nobody has answered; 2) a severe symptom (confused, hard to wake); 3) any other symptom or an answered call; 4) everyone else, highest risk first.
- **Columns:** patient (bed, name, one-line reason), tonight (tier pill and badges), next check, extra checks, actions.
- **Tier pill:** High or Routine. Never a percentage.
- **Badges:** "New plan, signed HH:MM"; each symptom by name; "Calling, HH:MM" then "You answered, HH:MM"; "Moved earlier"; "Low 3.6, HH:MM".
- **Next check:** "Now (was 07:30)" for a call or symptom; 15 minutes after a low reading, labelled "recheck after treatment"; otherwise the next routine time.
- **Actions:** "On my way" on an unanswered call. A reading box and "Save reading" once the nurse is with the patient. "Add a check" on every row, which becomes "Remove added check" and shows a dashed "Added by you, HH:MM" flag.
- A saved reading clears that patient's call and symptoms.
- **Low reading (3.9 or lower):** a dark panel with the four protocol steps from Chapter 14, recommendations 8 to 12, shown only if the doctor left the protocol on.
- **Over capacity:** when ordered plus added checks need more minutes than the shift has (5 minutes a check, 20 spare minutes a nurse), a banner gives both numbers and says nothing has been dropped. Extra nurses never add checks.

## Bedside card

- Shown only after the plan is signed. Given to every patient on insulin or a sulfonylurea, whatever their tier.
- Name and bed, a Listen button that reads the card aloud, one heading, one line about tonight's checks.
- Six picture buttons: shaky, sweaty, heart pounding, very hungry, confused, hard to wake. A tap tells the nurse and does not call. A tapped button stays dark until the next reading.
- Under the buttons: "Tapping a picture tells your nurse. It does not call them." and, after a tap, "Your nurse can see this and will check your sugar sooner."
- "Call my nurse" becomes "Calling your nurse" with a Cancel button, then "Your nurse is coming" once the nurse presses "On my way".
- A fixed line: "Hard to wake, or can't swallow? Use the call bell or shout for help now."
- No percentage, no tier, and never the words low risk or slight risk.

## Look

Colours, type and spacing are the CSS variables and classes at the top of `mockup/index.html`. Keep them.
Buttons are at least 44 px tall. Selected choices are dark with white text. Warnings use the brown-orange, never red and green together.
