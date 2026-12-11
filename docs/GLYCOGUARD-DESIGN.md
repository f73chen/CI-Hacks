# GlycoGuard — Shared interface standard

**Version 1.3 · Team design contract · 11 December 2026**  
**Scope:** Admin, Doctor, Nurse, Patient, shared clinical components.  
**Companion:** `glycoguard-design-template.html` — browser-viewable, interactive synthetic reference.  
**Baseline:** existing PR #17 design tokens; this is a refinement, not a new design system.

## 1. Product intent

Act as a senior product designer and frontend engineer. Build a calm, purposeful inpatient diabetes tool for busy clinicians and patients. Do not ship the first generic AI layout. Every visual decision must support a named task, a clinically meaningful fact or an actual interaction. Prefer familiar clinical documentation, medication reconciliation and ward worklist patterns to a SaaS dashboard.

The product identity is the clinical workflow itself: the doctor reviews documented information and a model estimate, signs a simulated plan when that feature is available, the nurse receives the signed plan and records bedside events, and the patient reports symptoms. Show actual status next to the object or action it describes. **Delete the standalone “Current fact / Next step / State” strip from v1.2.** Do not introduce an artificial timeline, additional dashboard feature or duplicated workflow status.

The chosen visual direction is cool white/grey surfaces, deep navy structure, IBM Plex Sans and one clinical teal accent. A compact opaque navy header is the proposed common shell; Diya approves and applies it once. Until approved, retain the existing header. No independent rebranding. Use a plain text wordmark; only adopt a genuinely team-authored asset if supplied and approved. This standard and its example states are not evidence of clinical validation or production readiness.

## 2. Fixed design tokens

Use existing semantic variable names; no new global tokens or font dependencies without Diya's approval.

| Existing token | Value | Intent |
|---|---|---|
| `--ink` | `#14202B` | Heading, important values, proposed opaque header |
| `--body` | `#2B3945` | Body text |
| `--muted` | `#4A5763` | Supporting information |
| `--page` | `#F2F5F7` | Application background |
| White | `#FFFFFF` | Main reading surface and controls |
| `--line` | `#DDE3E8` | Quiet separators, not essential control outlines |
| `--edge` | `#8A98A5` currently | Control outline; proposed accessible replacement `#75838F` for approval |
| `--teal` | `#0F5E6B` | Primary action, interactive links, selected state, focus |
| `--teal-dark` | `#0A424B` | Hover/pressed primary action |
| `--wash` | `#E2F1F3` | Selected background only |
| `--warn` | `#8F3A0B` | Clinical warning/error text with explicit label |
| `--warn-wash` | `#FFF4EC` | Warning surface where necessary |
| `--warn-line` | `#E7B877` | Supporting warning outline (not sole indicator) |

Teal is the only brand accent. Keep most surfaces neutral; do not assign a new color to each role, category or card. Semantic warning/error colors are exceptions, not a second brand palette. Never encode risk or urgency by brand color alone. If an existing approved clinical status color is necessary, retain its meaning and text label. A proposed darker control outline is illustrated in the reference, not yet a global-token change. Check actual rendered contrast: WCAG AA 4.5:1 normal text, 3:1 large text and meaningful control boundaries/focus where applicable. Never infer full accessibility from token contrast alone.

### Spacing and geometry

Use a **4px rhythm** for all margins, padding and layout gaps: 4, 8, 12, 16, 20, 24, 28, 32, 40, 48px (multiples of four). Reuse `--space-1` through `--space-6` (4–24px) first. Larger multiples may be used in local CSS for real section boundaries; no arbitrary values. A 1px border, 2–3px focus outline, icon stroke, font metrics and existing 6/8px radii are not spacing. Controls: 6px radius; genuinely bounded panels/overlays: 8px radius. No decorative shadows. A necessary floating overlay may use one consistent approved elevation treatment.

Rhythm is not uniform density: tight related data at 4–8px, controls at 8–16px, major sections at 24–32px. Do not wrap every section in a panel just to create spacing.

### Typography

One font family for headings and body: **IBM Plex Sans**, then system sans-serif fallback. Reuse the app's existing font loader. Standalone HTML uses installed IBM Plex Sans if present, otherwise the fallback; do not add remote font dependencies for the reference.

| Role | Size / line height | Weight |
|---|---|---|
| Page heading | 28 / 36px | 600 |
| Section heading | 20 / 28px | 600 |
| Subheading / prominent clinical fact | 16 / 24px | 600 |
| Body, controls, clinical table text | 16 / 24px | 400 (600 for action labels) |
| Supporting metadata and compact table headers | 14 / 20px | 400–500 |
| Primary numerical result | 40 / 44px | 600 |
| Patient reading text (where helpful) | 18 / 28px | 400 |

Use tabular numerals for aligned measurements, retain units and avoid excessive decimal precision. Do not use a giant value just because it is a number. Maintain heading semantics independently of size; no all-caps eyebrow headings, decorative numbering, mixed font styles or excessively light body text.

### Grid

Shared desktop content width: 1216px maximum with 32px gutters; mobile 16px. Doctor may use an asymmetric 2:1 content/detail split at desktop widths and stack on narrow screens. Admin is a compact operations page (up to 880px); nurse uses the full worklist width; patient stays readable at up to 640px. Align starts, data columns and action edges. No forced equal-width three-column layouts, centered paragraphs or uniform dashboard tiles. Let actual tasks dictate composition. Use bounded scroll regions for wide clinical tables rather than page-wide horizontal overflow.

## 3. Components and behaviors

| Component | Standard |
|---|---|
| Shell | Compact opaque header, wordmark, actual current role and one route back to Admin. Avoid duplicated role labels and sticky elements that jump. |
| Primary action | Teal, white text, 44px minimum height for touch flows, direct verb. One main action per task. |
| Secondary action | Neutral surface or text link; visible boundary/focus when needed. Reset is explicit, never disguised as routine navigation. |
| Inputs | Persistent label, units, meaningful error and correct type. No placeholder-only label. Preserve typed input on recoverable failure. |
| Tables | Real row/column headers, aligned numbers, readable units, restrained horizontal separators. Avoid a card for every row or value. |
| Disclosures | Native details/summary or equivalent accessible control. Expand full note, evidence, provenance and less-relevant facts without hiding decision-critical warnings. |
| Status | Real state beside relevant content: Saved example, Reading note, Pending review, Signed, Unavailable. No arbitrary dots, pills, decorative borders or status strips. |
| Warning | Concise explicit text near the decision. Never rely on color alone. Preserve the call-bell message and urgent clinical context. |
| AI area | Real operation label while pending, concise structured findings, source and actual review controls. No AI sparkles, chatbot greeting, artificial typing, fake progress or fabricated citations. |
| Empty/error | Plain reason and recovery action where supported. Do not add a fake working button to an incomplete workflow. |

All interactive elements must work. Stable hover/focus changes only; no lifting, bouncing, glow, parallax, scale shifts, decorative animation or automatic layout changes. Use short 120–160ms color/disclosure transitions only if needed; honor reduced motion. Use native focus and keyboard behavior. A 3px outline with visible offset is the existing pattern. Use meaningful labels for icons; 16–20px Lucide icons only if they clarify an action; no emojis, tinted icon tiles or generated avatars.

### Async state contract

Every real delayed operation must show the operation and status as soon as it starts; prevent duplicate submissions, keep focus stable, allow retry where safe and preserve valid results on partial failure. Use restrained, fixed-size skeletons only in data-heavy areas where dimensions are known and content is actually loading; never make a skeleton look like a numeric result. Do not obscure an existing clinical record while a refresh runs. No artificial timers, percentage progress or claims of activity not supplied by the backend. Show explicit unavailable, error, stale, empty, pending and success states. Content updates should not cause unnecessary layout shifts. If loading is slow, record latency and failures rather than disguising them with animation.

## 4. Role-specific templates (composition, not a card kit)

### Admin — operational console

Compact shell → current case as a plain summary with load/reset action → three compact workspace links → patient reports list. No large role cards, generic hero, duplicated “Admin / Demo control / Admin view” labels, or generic explanatory copy. Keep demo/live and synthetic-data status truthful. Move raw environment flags and configuration instructions into a disclosure or docs. Grace owns PatientReportsPanel internals; Diya owns its render position and shell. Test loaded/unloaded, reset, role navigation and reports received.

### Doctor — clinical review document

Patient identity and relevant context → note editor and Read note → actual 72-hour hypoglycemia risk + source/time horizon → relevant clinical findings first, remaining extracted inputs expandable → medication reconciliation with proposed review action, rationale, uncertainty and evidence → simulated clinician review/sign if implemented. Use asymmetric hierarchy with one focal numerical result; not three equal KPI cards. Use compact table rows for medicines, including dose/schedule and home vs documented hospital administration. Keep evidence near the relevant decision, with full source details available. No large dark summary block, dashboard handoff strip, duplicated progress markers or fake prescriptions. Unknown is not zero or normal. Separate what-if model associations from causal treatment effects. The active component is `doctor-plan.tsx`, not the legacy `doctor.tsx`. Test unread note, actual extraction pending, valid estimate, partial failure/evidence unavailable, stale results, and signed state only when supported. Never hide missing data or allow stale or unsupported recommendations to become actionable.

### Nurse — ward worklist

Ward/shift and demo context → signed-patient table → recent symptoms, glucose and next check → immediate bedside actions and event log. The worklist is the page, not a collection of cards. Keep columns and sorting defined by #8, including patient identity, risk, insulin/SU, kidney, eating, last glucose, next check, symptoms and actions; align values and maintain accessible table scrolling on small screens. Prioritize actual alerts with text and time, not invented priority colors or redundant status dots. Label sample patients and manual overrides. Only implemented, authorized events can be recorded; no orders or treatment directions generated by UI. Test no signed plans, populated sample ward, new symptom report, overdue check, logged action and amended events as supported by #8. Coordinate patient event integration with Grace.

### Patient — accessible reporting form

Plain question → emergency call-bell notice → labelled symptom selection (native checkboxes or equivalent large controls) → optional text/voice and questions → single Send to nurse action → actual submission status. Use mobile-first reading order, plain language and at least 44px targets. Cards may be useful as large selectable options but prefer lightweight rows and clear checkmarks when easier to scan. Do not add clinician statistics, medication advice, simulated risk or unconfirmed nurse receipt. Preserve actual language/voice support; don't promise Hindi speech if unavailable. Test symptom selection, optional questions, microphone permission failure, recording/transcribing states, submission error and actual success. Do not expose clinician-only data.

### Shared clinical components

Use one table/disclosure style with aligned labels and values, no decorative initials avatars, unnecessary history badges, repeated headings, accent rails or nested cards. Preserve public exports and props. Test reachable consumers after all role branches are integrated; explicitly record unmounted components and untested states. No extra data fetches or dependency changes solely for appearance.

## 5. Review against the anti-vibe-code references

Mark each applicable criterion **Pass / Fail / N/A / Not tested** with evidence from actual rendered screens; the template is not evidence of an app pass.

| Review dimension | Reject / correct |
|---|---|
| Color | Neon, purple gradients, competing accents, decorative tints, arbitrary side rails; use teal and meaningful warning semantics only. |
| Surfaces | Glow, glass, unnecessary shadows, nested cards, repeated rounded panels; use flat structure and whitespace. |
| Layout | Generic hero and icon-feature grids, equal-width KPI columns by default, forced identical layouts, centered blocks, random gutters, excessive dividers. |
| Typography | Improvised sizes, random weights, serif/editorial or terminal presets, decorative eyebrows and numbered headings; follow ramp. |
| Iconography/status | Sparkles, emojis, giant icons, tinted icon boxes, initials avatars, meaningless dots and badges; every visual mark must have purpose. |
| Identity | No fashionable replacement aesthetic, fake handmade assets, generated patient imagery or manufactured product motif. Derive identity from real clinical tasks and team-approved brand choices. |
| Copy | No marketing slogans, generic AI prose, repetitive labels, jokes, fake testimonials, invented metrics, filler or test text. Write direct task language. |
| Interaction | No broken controls, dead links, layout-shifting hover, fake typing/progress, unpredictable motion, or missing feedback. |
| Technical | Valid page titles/descriptions and intentional favicon; correct working routes, keyboard and responsive behavior. If public share pages actually exist, use approved non-sensitive Open Graph assets and verified social links. The private clinical workspace has no legitimate need for invented social links or share imagery. Never expose patient data in metadata. |
| Clinical integrity | Keep source, units, time window, actual model status, uncertainty, missingness, warning and physician review. Do not add fake clinical outputs, unsupported claims or unimplemented actions. |

## 6. Deliberate design process and release evidence

1. Inspect the actual current route before changing code. List problems, file names, constraints and the elements that must remain.
2. Where layout is genuinely undecided, compare two small alternatives using the same approved synthetic case and states (e.g., document-style vs card layout). Prefer the one that lets users find information and act faster. Do not generate multiple full applications, switch fonts, or invent assets for novelty. The approved v1.3 layout is the default; justify any deviation in the PR.
3. Make small reviewable changes within file ownership. Reuse current components and real data; no additional dependencies. Review the result rather than trusting the first generation.
4. Test 1440×900, 1280×800, 1024px tablet and 390px phone using equivalent populated and error states. Verify no page-level horizontal overflow, overlapping controls, clipped labels, disappearing warnings or keyboard traps. For wide tables, use an accessible labelled horizontal scroll area. Verify real clicks, native navigation, disclosures, forms, focus, touch targets, contrast and async behavior. Record failures and not-tested states honestly.
5. For each PR include screenshots of the same synthetic workflow before/after, the checks above, changed files, rationale for kept exceptions, and `npm run lint`, `npm run typecheck`, `npm run build` outcomes. Review actual clinical handoff after integration, not isolated static screens. Remove dead CSS only after all consumers are inspected and outstanding branches are merged.

## 7. Team ownership — avoid merge conflicts

| Owner | Issue | Exclusive UI files |
|---|---|---|
| Diya | #10, #11, #12 | `app/app/globals.css`, `app/app/layout.tsx`, `app/components/workspace.tsx`, `app/components/admin-shell.module.css`; integration |
| Shraddha | #13 | `app/components/doctor-plan.tsx` and doctor-local styles |
| Vaishnav | #8, #14 | `app/components/nurse.tsx`, Nurse wiring in `views.tsx`, nurse-local styles; coordinate functional changes |
| Grace | #15, #20 | `app/components/patient.tsx` and patient-local styles, including Admin report panel |
| Anunya | #16 | `app/components/clinical.tsx`, `app/components/clinical.module.css`; preserve exports and props |

Use each issue's actual allowlist and agreed integration baseline. Do not reopen or rewrite completed work just to match a specimen; record residual polish in the integration PR. Shared global changes only by Diya, coordinated once. Do not modify backend logic, shared state, routes, APIs, contracts, fixtures, models or dependencies for visual work. Functional fixes require explicit coordination, including Grace/Vaishnav's patient-to-nurse event wiring. Independent branches, sequential reviewed PR merges, no force pushes. Synthetic/approved data only; keep keys local.

Local app preview on each laptop: from the agreed branch run `cd app`, `npm ci`, `npm run dev -- --hostname 127.0.0.1 --port 3149`. Open `http://localhost:3149/admin`. Follow `app/README.md` for backend requirements. Localhost is machine-specific; share screenshots and PR links, not local URLs. The companion HTML is independent: open it directly in a browser, no installation or backend. Its state selector and controls exercise local illustrative states, not real inference, transcription, order signing or communication. Do not copy its sample state logic into production.

## 8. Copy-ready team agent instruction

> Follow `docs/GLYCOGUARD-DESIGN.md` v1.3 and the assigned issue. Inspect the actual route and compare the companion HTML's corresponding synthetic state. Use the 4px spacing rhythm, exact type ramp, one teal accent, flat surfaces, compact controls and task-specific composition. Remove generic grids, nested panels, artificial handoff strips, redundant labels and decorative status marks. Compare realistic populated, pending, empty and error states; keep every actual interaction usable. Preserve all clinical information, sources, uncertainty, accessibility and role boundaries. No fake outputs, new dependencies or changes outside file ownership. Use the existing shared tokens; coordinate the proposed shell/control-outline changes with Diya. Preview on port 3149, run checks and share screenshots with any untested states explicitly identified. Do not merge automatically.

## References

- Jeff Humble, [7 Signs a UI Has Been Vibe Coded (And How to Avoid Them)](https://www.thefountaininstitute.com/blog/signs-vibe-coded-ui).
- Aftermark AI, [Vibe Coded Websites Report](https://docs.google.com/document/d/e/2PACX-1vTnLEdwSF1HPkuwOkuNneXGCaQAw5N2nnRf7cX_B4zuBLf2VTMi4Yh59gqS-eeVqYpa11iFQYmRjVBW/pub).
- Creative Mind Habits, [How to make your vibe-coded app not look vibe-coded](https://www.creativemindhabits.com/posts/2026-06-21-how-to-make-your-vibe-coded-app-not-look-vibe-coded/).
- MindStudio, *How to Make Your AI-Generated Website Not Look Vibecoded*, edited by Luis Chavez-Mattos (23 October 2026), team-supplied article text. Adapt its emphasis on real product context, comparison of variants and state-specific review.
- Team-supplied senior product designer/front-end quality brief: strict rhythm, typography, disciplined color, component consistency, purposeful interactions, reliable async behavior, grounded copy and technical finish.

These sources inform our design criteria; this document adapts them to an internal clinical research prototype rather than treating landing-page marketing features as clinical requirements.
