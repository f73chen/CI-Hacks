# Stage 2 frontend

From the repository root, use Node.js 20.9 or newer.

```sh
cd app
npm ci
npm run dev
```

Open http://localhost:3000. Load Mrs. Gupta’s case in Admin, switch to Doctor to analyze the admission, record a synthetic bedside observation in Nurse, then inspect the shared readings in Patient. Admin reset restores the fixture and clears assessment, observations and conversations. The demo keeps state in memory across role navigation. Reloading the browser starts a fresh session.

```sh
npm run lint
npm run typecheck
npm run build
```

## Implementation and integration

Next.js App Router, TypeScript, Tailwind CSS and Lucide follow issue #1’s proposed default. The reusable UI uses native controls and local styling, with no shadcn runtime or extra component dependencies. The framework remains open in DECISIONS.md. The working name is configurable in `lib/fixture.ts`.

- The fixture uses the organizer’s synthetic case in `docs/official/diabetes-challenge.md`. Home medications are reported history. Actual hospital administrations for hours 0–8 remain unknown. Bedside readings and nursing notes are separate from static admission inputs.
- `lib/contracts.ts` defines the UI contracts. The provisional mapping covers the free-text admission note, baseline glucose in mmol/L, and separately documented hospital administrations. A1c remains in the source fraction and other lab and vital units remain as written. Blank inputs stay null or absent. The mock adapter displays a fixed illustrative probability regardless of the inputs.
- `lib/adapters.ts` supplies the async prediction and assistant interfaces. The prediction mock reports missing inputs and raises an error when both editable admission inputs are blank. Assistant replies are scripted and questions over 300 characters exercise the error state. There are no external API calls, credentials or persisted patient data.
- Before live integration, confirm the artifact and schema with the Stage 1 owner, including names, timing, units, missing-value policy, and which administrations qualify. Ensure the server validates and maps admission inputs before calling the exported model. Future Cohere calls belong server-side using `CO_API_KEY`. Guideline citations and model explanations need reviewed sources and an agreed representation before display.
