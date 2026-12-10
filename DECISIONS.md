# Team decisions

Only what's under "Decided" has been agreed by the team. Everything in docs/research/ is background, not a decision. When the team agrees something, add a line under "Decided" and remove it from "Still open".

## Decided

Each entry: date · decision · who agreed · reason (optional)

- Dec 9 · Track: diabetes · the team, as Grace reported on Dec 10
- Dec 9 · Lean toward riskier, more ambitious, and more impactful solutions, such as agents · the team, as Grace reported on Dec 10
- Dec 9 · Aim to max out the rubric, without feature bloat. The demo needs a cohesive story and a sensible UI and UX. The problem can be one that's very costly or affects many people, where current solutions fall short in a way the team can prototype with the tools available · the team, as Grace reported on Dec 10

## Still open

For the team:

- Product: the user, the moment, and what it does
- Level of automation, and which steps are agentic
- Which error direction matters more: catching more cases, or safely ruling out
- Stage 1 model family and features
- How Stage 1 is validated and reported: the cross-validation scheme, whether the validation set joins it, the subgroups, and the decision-curve range
- Stage 1 export format (the handbook prefers a compact JSON artifact, XGBoost JSON, or ONNX over pickle or joblib)
- Shared feature schema between the stages: file location and owner
- Interface framework
- Retrieval approach and storage
- Which models handle which steps
- Units policy
- Demo plan: live or cached, and the backup
- Safety principles
- Owners for Stage 1, Stage 2, the interface, and the pitch
- Build order: for example, end to end first, or one stage in depth first

Stage 1's prep code lists its own open settings with `config.list_open_settings()`.

Waiting on the organizers:

- Each track's benchmark: the model, the metric, and whether teams see their test-set score before demos
- Whether per-feature training medians, means, and standard deviations may leave HDN, as they would in a linear model's JSON, including when one value or a few dominate a feature
- Whether HDN sets a minimum group size for results that leave it, and whether it counts patients or rows
- The diabetes prediction target and the recommended guideline chapters (with the challenge prompt)
- Test-set scoring and prediction submission instructions (with the challenge prompt)
- Whether file download works in HDN, or only copy-paste
- What the 1:00 PM Friday final submission includes

[stage1/hdn_questions.md](stage1/hdn_questions.md) has more questions for the organizers and the kickoff documents, with why each matters.
