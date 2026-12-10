# Team decisions

Only what's under "Decided" has been agreed by the team. Everything in docs/research/ is background, not a decision. When the team agrees something, add a line under "Decided" and remove it from "Still open".

## Decided

Nothing yet. Each entry: date · decision · who agreed · reason (optional)

## Still open

For the team:

- Track
- Product: the user, the moment, and what it does
- Level of automation, and how agentic
- Which error direction matters more: catching more cases, or safely ruling out
- Stage 1 model family and features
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

Waiting on the organizers:

- Each track's benchmark: the model, the metric, and whether teams see their test-set score before demos
- Whether per-feature training medians, means, and standard deviations may leave HDN, as they would in a linear model's JSON
- Whether HDN sets a minimum group size for results that leave it
- The diabetes prediction target and the recommended guideline chapters (with the challenge prompt)
- Test-set scoring and prediction submission instructions (with the challenge prompt)
- Whether file download works in HDN, or only copy-paste
- What the 1:00 PM Friday final submission includes
