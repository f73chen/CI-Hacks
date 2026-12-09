# Pitch Playbook

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement and rubric may change what applies.

**Read sections 1 to 3 first (about 6 minutes). The rest is reference.**

Built from advice by hackathon organizers and judges, essays by Y Combinator partners, a few studies on what clinicians want from AI tools, and the official event materials. Where sources disagree, both sides are shown. Sources are at the end.

---

## 1. What the sources agree on

1. **Clarity wins.** Hackathon judges say a strong project with a confusing demo loses to a simpler one they understand. They also say to remove every place the demo could stall.
2. **Say what it does and why users will want it.** Paul Graham names these as the two goals of a demo day presentation.
3. **Test the one-liner.** Michael Seibel's "email test": send a two-sentence description to a smart friend and ask them to explain it back. If they ask clarifying questions, rewrite it.
4. **Use plain language** and drop the jargon (Seibel).
5. **Use few, simple slides.** Kevin Hale suggests about 5 to 7 slides for a demo day, with large type and simple, legible content. He dislikes screenshots because they're usually unreadable.
6. **Numbers help** make a problem concrete.
7. **Show only what works, and keep to time.**
8. **Have backups:** a screen recording, slides saved as a PDF, and screenshots. If you fall back on a recording, narrate it live so it still feels live.
9. **Rehearse with people whose background is like the judges'.**

## 2. Where sources disagree: demo live or not?

- **Hackathon guides assume a working demo.** AngelHack describes demos as usually two to five minutes, with three the most common slot.
- **Some sources warn against it.** Y Combinator's Demo Day guide (Geoff Ralston, written for an investor audience) advises against live demos and video at Demo Day. One hackathon judge's guide also advises against relying on a live demo.
- **The options:**
  - a live demo with a recorded backup
  - a recorded demo narrated live
  - screenshots built into the slides
- **How to choose:** how stable the app is by Friday late morning, and how the room is set up.

## 3. Our format: what's known and what's estimated

**Known (official materials):**
- About 10 teams of four.
- Friday schedule (approximate): final submissions and pitch prep at 1:00 PM, project demonstrations at 2:00 PM, judging at 3:15 PM.
- The handbook says the exact judging rubric will be shared at kickoff. Its four themes are clinical impact, prediction task quality, use of Cohere capabilities, and creativity.

**From the orientation call:**
- Prof Sen called the Stage 2 app "kind of the main thing" and said judges look for the story. His word for it was "AI dashboard", meaning the whole app, not a particular interface.
- Amol said teams will be judged on the presentation "more than anything".
- The handbook still lists prediction quality as a theme in its own right.
- Judges arrive at the Friday networking lunch.

**Estimate:** if demos run back to back in one room, each team gets about 7 minutes, including changeover and questions. That suggests preparing a short version and a longer one.

**Audience:** the official page says senior leaders from the AI sector, the health sector, the provincial government, and both national governments may be present at the ceremony.

## 4. A common structure (one option)

Many hackathon guides use some version of this sequence. Most give the demo the largest share of the time.

| Beat | Purpose |
|---|---|
| Opening line | What it is, in one sentence |
| Problem | Who's affected and how much, with one number |
| Solution | What you built, for whom, and at what moment |
| Demo | One realistic case, end to end |
| Evidence | How well it works, in terms the audience uses |
| Safety and privacy | How it handles errors, oversight, and patient data |
| What's next | One concrete next step |

For the problem beat, facts with their sources, sorted by track, are in the fact bank in [direction-evidence.md](direction-evidence.md).

## 5. Slides

- About 5 to 7 for a demo-day format, simple enough to read from the back of the room (Hale).
- Diagrams beat screenshots. If you need an interface image, crop and enlarge one element.
- One idea per slide.

## 6. Demo practicalities

- **Script it.** Write out the exact path, pre-load inputs, avoid typing long text live, and enlarge the interface.
- **Consider splitting roles,** with one person speaking and one driving the demo (Salesforce's advice). Practise together.
- **Plan for API problems.** The handbook notes that embed and rerank rate limits are shared across the event. Cohere's docs note that structured-output requests are slower for the first few calls with a new schema. Warming up, or caching results for the demo case, reduces the risk.
- **Check the display and resolution** before your slot.
- **Prepare the backups from section 1.**

## 7. What clinicians may ask about AI tools

The evidence here is thin: two small qualitative studies, one commentary, and one vendor opinion piece. Treat it as a guide to likely questions, not as settled findings.

- **Validation, training data, and thresholds.** Mingels et al. 2026 interviewed 8 clinicians and 8 AI experts in Dutch tertiary care. Clinicians wanted information about these.
- **Local validation and drivers.** Yang et al. 2019 studied heart-pump implant decisions. Clinicians wanted validation, ideally on their own hospital's data, and wanted to know which modifiable factors drove a prediction. Few factors are modifiable for a condition already present on arrival, so this may not carry over.
- **Whole-system safety.** Habli, Sujan, and Lawton 2024 argue clinicians should ask about edge cases, model drift, and accountability, not just headline accuracy.
- **Citations.** A 2025 opinion piece by a decision-support vendor argues that citations to evidence should be core to any answer.

## 8. Question bank

Prepare one- or two-sentence answers.

**Clinical**
- What happens when the tool is wrong?
- Where does it fit in a shift, and who sees it?
- What's the threshold, and how often would it fire?
- How was it validated, and what are the limits of the data (synthetic or single-site)?

**Data and ML**
- How did you prevent leakage?
- Is it calibrated?
- Why this model?
- How do you handle missing data?
- How does it perform across subgroups (for example sex, age, income quintile, or hospital, depending on what the data has)?

**LLM and Cohere**
- What does the LLM do that the model doesn't?
- How do you limit hallucinations?
- Which Cohere features did you use, and why those?

**Impact and policy**
- How do you handle privacy and consent?
- What would a pilot need?
- What would a regulator ask for?
- How would it work in India?
- What would it cost to run?

## 9. Elevator pitch templates

**30 seconds:** "[Problem in one sentence, with a number]. We built [name], which [what it does] for [who] at [moment]. In our tests, it [result in plain terms]. [How it stays safe]. Next, we'd [step]."

**One line:** "For [user] who [need], [name] is a [category] that [benefit]. Unlike [current approach], it [key difference]."

## 10. Media and protocol reminders

From the official page and the orientation call:
- Have the elevator pitch ready.
- Use plain language.
- You can decline interviews.
- Use the bridging lines for off-topic or political questions.
- Ryon Jones (University Relations) will be in the room when media are present.
- Put phones away during formal remarks.

## Sources

- JetBrains, "How to win a hackathon: notes from the judging table" (2026): https://blog.jetbrains.com/ai/2026/06/how-to-win-a-hackathon-notes-from-the-judging-table/
- Paul Graham, "How to Present to Investors": https://paulgraham.com/investors.html
- Michael Seibel, "How to Pitch Your Company" (Y Combinator, 2016): https://www.ycombinator.com/blog/how-to-pitch-your-company/
- Kevin Hale, "How to Design a Better Pitch Deck" (Y Combinator, 2015): https://www.ycombinator.com/blog/how-to-design-a-better-pitch-deck
- Geoff Ralston, "A Guide to Demo Day Presentations" (Y Combinator, 2016): https://www.ycombinator.com/blog/guide-to-demo-day-pitches/
- AngelHack, hackathon demo tips (2026): https://angelhack.com/blog/10-tips-to-help-you-rock-your-next-hackathon-demo/
- Browser Use, how to win hackathons (2026): https://browser-use.com/posts/how-to-win-hackathons
- Reskilll, 3-minute pitch tips (2026): https://blogs.reskilll.com/hackathon-demo-presentation-tips-pitch-3-minutes-win-2026/
- Salesforce (Quinton Wall, 2014), speaker and demo driver: https://developer.salesforce.com/blogs/2014/07/deliver-winning-pitch-hackathons
- Hack Upstate (2016), demo tips: https://medium.com/@hackupstate/8-tips-to-a-successful-hackathon-demo-and-presentation-4d1ae83415ad
- Demo backups:
  - Navattic: https://www.navattic.com/blog/how-to-run-impactful-product-demos
  - Red Gate (Greg Low): https://www.red-gate.com/simple-talk/?p=111618
  - UNT: https://openbooks.library.unt.edu/seworkbook/chapter/chapter-11-demos
- Rehearsing with judge-like people, and not relying on a live demo (Davidson): https://levelup.gitconnected.com/how-to-win-a-hackathon-ee740c6d47db
- Mingels et al., JMIR Medical Education 2026: https://mededu.jmir.org/2026/1/e85228
- Yang et al., "Unremarkable AI" (CHI 2019): https://arxiv.org/abs/1904.09612
- Habli, Sujan, Lawton, Future Healthcare Journal 2024: https://eprints.whiterose.ac.uk/id/eprint/227995/
- MedCity News (2025 opinion piece): https://medcitynews.com/2025/06/6-questions-to-ask-before-integrating-ai-into-a-clinical-workflow/
- Cohere structured outputs (first-request latency): https://docs.cohere.com/docs/structured-outputs
- Official materials: [the handbook](../official/cohere-technical-handbook.pdf), [the event page](../official/event-page.pdf), and the orientation call transcript (not in this repo)
