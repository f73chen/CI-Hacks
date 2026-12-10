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

- The diabetes benchmark: the model, the metrics, and the values (the challenge gives none). A mentor said on Dec 10 that Cohere's diabetes baseline AUC is 0.65. The model and metrics are still pending organizers
- Whether per-feature training medians, means, and standard deviations may leave HDN, as they would in a linear model's JSON, including when one value or a few dominate a feature
- Whether HDN sets a minimum group size for results that leave it, and whether it counts patients or rows
- Whether file download works in HDN, or only copy-paste
- How the evaluation PNG leaves HDN for the Google Drive folder, and when it's due
- What the 1:00 PM Friday final submission includes
- Whether criterion 3 is scored as the rubric's "Use of Cohere" or the challenge's "advanced features and functionalities"
- Whether code "68:20." is meant to bring alfacalcidol-only patients into the cohort
- What Mrs. Gupta's first-8-hour medication inputs should be, since her note lists home medications
- Whether rescue drugs for a low (dextrose, glucagon) belong in the medication features
- Whether Baseline Values ends at hour 0

On Dec 10, the diabetes challenge statement answered the prediction target, the guideline chapters, and the test-set scoring and submission steps. See [docs/official/diabetes-challenge.md](docs/official/diabetes-challenge.md) and AGENTS.md section 1.

[stage1/hdn_questions.md](stage1/hdn_questions.md) has more questions for the organizers and the kickoff documents, with why each matters.
