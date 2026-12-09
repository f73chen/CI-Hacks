# Cohere technical handbook (text copy)

Text copy of the parts of the organizers' "Student Technical Handbook & Starter Guide" that matter for coding. Transcribed on Dec 9, 2026 from [cohere-technical-handbook.pdf](cohere-technical-handbook.pdf) in this folder. If this copy and the PDF differ, the PDF wins.

Left out: the HDN account item and the support line in section 03, section 4.1 (signing in to HDN, joining the event, creating the Cloud Identity, and linking the HDN Google account in the Google Cloud console), step 5 of section 4.2 (creating a workspace and opening the Launch Research Environment link), and the figures, which are screenshots of the HDN and Google sign-in screens.

---

**CANADA–INDIA AI HACKATHON · Student Technical Handbook & Starter Guide**

- EVENT: Thu Dec 10 (afternoon kickoff) – Fri Dec 11, 2026 · Cohere Toronto Office (~40 students / 10 teams of 4)
- ONBOARDING: Mon, Dec 7, 2026 · 7:00–8:30 PM EST · Student Onboarding & Cohere Technical Q&A

## 01 · Overview: Hackathon Overview & Two-Stage Workflow

Each team of 4 chooses one of two clinical AI challenge tracks and builds an end-to-end, two-stage system combining classic clinical machine learning with Cohere's LLM and retrieval stack.

> **NOTE · CHALLENGE PROMPTS & CLINICAL DATASETS**
> Exact clinical challenge statements, cohort/outcome definitions, evaluation scripts, and standardized synthetic patient scenarios will be shared separately by the clinical challenge leads. This handbook prepares your technical workflow, privacy guardrails, Health Data Nexus (HDN) environment, Cohere API setup, and high-level evaluation focus ahead of kickoff.

**STAGE 1 · HEALTH DATA NEXUS (HDN): Classic ML Prediction**

- Train a lightweight binary ML model in Cloud / GCP Jupyter (~2–3 hrs recommended; parallelize across your team).
- Evaluate on the held-out test set per your track's challenge instructions.
- No outbound Cohere or external LLM API calls from inside HDN.

→ **EXPORT MODEL ARTIFACT ONLY · ZERO PATIENT DATA LEAVES HDN** →

**STAGE 2 · STUDENT LAPTOPS + COHERE SAAS API: LLM-Powered Clinical Application**

- Load exported Stage 1 model locally as an agent tool.
- Read unstructured clinical note → extract covariates → run ML model → ground advice in Canadian clinical guidelines.
- Demo & judge on standardized synthetic patient scenarios.

> **GOING BEYOND · ENCOURAGED**
> Once the clinical challenge prompts are released, teams are encouraged to go beyond a minimal baseline—for example, surfacing transparent risk-factor explanations, flagging missing clinical labs, or building proactive, guideline-grounded clinician or patient workflows.

## 02 · Guardrails: Strict Privacy & Evaluation Rules (Do's & Don'ts)

Because Health Data Nexus hosts protected clinical datasets, all teams must follow these non-negotiable rules:

**DON'TS · ZERO TOLERANCE**

- NEVER export, copy, download, or screenshot patient rows, tables, or clinical data out of Health Data Nexus.
- NEVER paste real patient data into Cohere APIs, ChatGPT, Claude, Copilot, Cursor, or any external tool.
- NEVER call external LLM APIs from inside the Health Data Nexus notebook environment.

**DO'S · PERMITTED WORKFLOW**

- DO export ONLY your trained, lightweight Stage 1 model artifact + feature schema (zero patient data embedded).
- DO use an AI coding assistant in a separate browser tab during Stage 1 for generic Python / ML help only — zero patient data pasted.
- DO test and demo Stage 2 on synthetic unstructured patient scenarios only (standardized synthetic hospital admission notes will be provided for fair demos and judging).

## 03 · Readiness: Pre-Event Checklist (partial)

Bring your own laptop and complete every item below before Thursday Dec 10 kickoff:

- Python 3.10+ installed locally with pip (or uv) working.
- Editor & AI Coding Assistant ready: Bring your preferred code editor and AI coding assistant (Cursor, VS Code + GitHub Copilot, Claude Code, Codex, OpenCode, or browser-based assistants). Any additional hackathon-provided coding tool instructions will be shared separately if available.
- Cohere SaaS API Key received & verified: Once your individual hackathon key is distributed, run the 30-second smoke test in Section 5.2 before arriving on Thu Dec 10. (Hackathon API keys are temporary evaluation keys provisioned for this event and will expire after the hackathon.)
- UI / Frontend stack of choice (optional): Teams are free to build Stage 2 in any framework (Streamlit, Gradio, FastAPI + HTML, Next.js, etc.).

## 04 · Stage 1: Health Data Nexus (HDN) Setup & Model Training (partial)

> **Stage 1 Scope:** Train a lightweight binary prediction model inside Health Data Nexus (~2–3 hours recommended so your team has ample time for Stage 2). Keep the model lightweight enough to run comfortably on a standard laptop CPU, and export only the trained model artifact + feature schema (zero patient data).

### 4.2 Create Your Workspace, Launch Jupyter & Export Your Model

**STEP 6 · Configure & Create Your Research Environment**

| Setting | Value |
|---|---|
| Region | us-central1 (no change). |
| Project | Dropdown menu — select the dataset for your chosen challenge track. |
| Instance Type | Start small: N1, 2 CPU (7.5 GB RAM) or N1, 4 CPU (15.0 GB RAM). You may change this if more RAM is required later. |
| Environment Type | Select Jupyter or Collaborative Jupyter (lets you add team members by their HDN emails to work in the same space). |
| Persistent Disk | 20 GB. |
| GPU Accelerator | Not available to start; as things spin up, 1 GPU-enabled workspace per team. |

Click Create environment. Provisioning typically takes 3–10 minutes.

**STEP 7 · Open Jupyter, Access Data & Install Packages**

When your Research Environment is created, you will see it listed under Research Environments. Click the Open button — a new tab will open in your selected analysis environment (e.g., Jupyter). You can access the dataset in the `/gcs/` folder. Terminal access is also available in Jupyter Launcher, allowing you to install any Python packages you need.

> **Exporting Your Model (Zero Patient Data):** Export only trained weights + feature schema (never patient records or raw rows); trained lightweight models (including tree-based models such as XGBoost) are permitted for egress under HDN's aggregated-results policy. Prefer a compact JSON model artifact, XGBoost JSON, or ONNX over pickle / joblib for version portability and easy zero-PHI verification. (If direct file download is disabled in your HDN workspace, copying a compact JSON artifact out of Jupyter is a fast, verified fallback.)
>
> **Held-Out Test Evaluation:** Exact test-set scoring and prediction submission instructions will be provided alongside your challenge prompt.

## 05 · Stage 2 Technical Reference: Building with Cohere (On Your Laptop)

Complete quickstart and technical reference for integrating Cohere's SaaS API (https://api.cohere.com) with your exported Stage 1 ML model on your laptop. How you design the agent loop, retrieval pipeline, and UI is completely up to your team. General API docs: docs.cohere.com (hackathon-only experimental models below are not listed in public docs).

### 5.1 Recommended Libraries & Cohere Model Matrix

| Library | Role | Why |
|---|---|---|
| `cohere` (`ClientV2`) | Chat, Tool Use, Embed & Rerank | Direct access to native tool calling, streaming, grounded citations, structured JSON outputs, Embed, and Rerank — no wrapper lag or model-ID issues. |
| Pydantic | Schema & validation | Typed validation for ML model inputs and structured LLM outputs. |
| LangGraph (optional) | Agent orchestration | Lightweight stateful graph if you want explicit multi-step control (model → tools → output). |
| Chroma (optional) | Local vector store | Zero-infra local vector DB if you index Canadian clinical guidelines with Cohere Embed + Rerank. |
| Exa (optional) | Bounded web search | $0 Starter tier ($10 of free credits by default, no credit card required, ~2,500 Lite searches) with `include_domains` restricted to trusted medical sites. |

**COHERE MODELS (https://api.cohere.com)**

| Capability | Env var | Model ID | Best used for |
|---|---|---|---|
| Agentic Chat | `COHERE_CHAT_MODEL` | `command-a-plus-05-2026` | Flagship reasoning, covariate extraction, tool calling, structured JSON, citations. |
| Fast Chat \* | `COHERE_CHAT_MODEL` | `north-internal-experimental` | Fast, lightweight chat and multi-step agent loops (North internal experimental model). |
| Embeddings | `COHERE_EMBED_MODEL` | `embed-v5.0-pro` | Indexing Canadian clinical practice guidelines. |
| Reranking | `COHERE_RERANK_MODEL` | `rerank-v5.0-pro` | Reordering retrieved guideline passages for precision. |
| Doc Parsing (opt.) | `COHERE_PARSE_MODEL` | `parse-v5.0` | Extracting clean text & tables from clinical guideline PDFs (`co.parse(...)`). |
| Translation (opt.) \* | `COHERE_TRANSLATE_MODEL` | `north-small-translate-1.0` | Optional multilingual translation via `co.chat(...)` (North internal experimental model). |
| Transcribe (opt.) | `COHERE_TRANSCRIBE_MODEL` | `cohere-transcribe-03-2026` | Optional speech-to-text for voice clinical inputs (`co.audio.transcriptions.create(...)`). |

> **\* NOTICE · NORTH INTERNAL EXPERIMENTAL MODELS**
> `north-internal-experimental` and `north-small-translate-1.0` are North internal experimental models. They are not publicly available and are being made available in a silo exclusively for this hackathon.

**Key Implementation Notes**

- Use `cohere.ClientV2` directly (avoid `langchain-cohere`). Preserves native documents / citations and structured JSON schemas, and avoids wrapper incompatibilities with private/experimental model IDs.
- Keep numerical prediction inside your exported Stage 1 ML model. Let the LLM parse natural-language clinical notes into validated covariates, invoke your local model as a tool, and ground recommendations in clinical guidelines.
- Respect shared org rate limits. Hackathon evaluation keys have generous chat & transcribe allowances alongside shared org-level embed/rerank limits. Cache embeddings to disk, avoid tight unthrottled loops, and retry HTTP 429 (`cohere.errors.TooManyRequestsError`) with exponential backoff.
- Keep secrets in environment variables. Never hardcode API keys in source files. Hackathon API keys are temporary evaluation keys and expire after the event.

### 5.2 Install Packages & Verify Your Cohere API Key

SHELL · PYTHON ENVIRONMENT & CREDENTIALS

```sh
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install cohere pydantic joblib scikit-learn     # joblib + scikit-learn if loading a .joblib model
# Optional depending on your stack: langgraph chromadb exa-py httpx

# macOS / Linux (Windows PowerShell: $env:CO_API_KEY="<your-cohere-api-key>")
export CO_API_KEY="<your-cohere-api-key>"
export COHERE_CHAT_MODEL="command-a-plus-05-2026"   # or north-internal-experimental
export COHERE_EMBED_MODEL="embed-v5.0-pro"
export COHERE_RERANK_MODEL="rerank-v5.0-pro"
# Optional: COHERE_PARSE_MODEL="parse-v5.0", COHERE_TRANSLATE_MODEL="north-small-translate-1.0",
#           COHERE_TRANSCRIBE_MODEL="cohere-transcribe-03-2026"
# Optional ($0 free tier, no credit card): EXA_API_KEY="<your-exa-key>" (https://dashboard.exa.ai/api-keys)
export EXPORTED_MODEL_PATH="./models/stage1_model.joblib"
```

SHELL · 30-SECOND API SMOKE TEST & STREAMING QUICKSTART

```sh
python -c '
import os, cohere
co = cohere.ClientV2()  # reads CO_API_KEY, targets https://api.cohere.com
res = co.chat(
    model=os.environ["COHERE_CHAT_MODEL"],
    messages=[{"role": "user", "content": "Reply with OK if you can read this."}],
)
print("\n".join(c.text for c in res.message.content if c.type == "text"))
'
# Streaming UIs (Python):
# for ev in co.chat_stream(model=MODEL, messages=messages):
#     if ev.type == "content-delta" and getattr(ev.delta.message.content, "text", None):
#         print(ev.delta.message.content.text, end="", flush=True)
```

**STAGE 1 → STAGE 2 PRACTICAL MODEL-EXPORT TIPS**

- **Prefer portable weights over pickle / joblib:** Exporting a small JSON artifact (weights, scaler means/stds, imputation medians, threshold) or XGBoost JSON / ONNX avoids Python/ scikit-learn version mismatches, makes zero-PHI verification human-auditable, and makes per-feature risk drivers trivial.
- **Train on real Canadian SI units:** Clinical datasets often include both normalized [0, 1] tables and raw SI-unit tables (mmol/L, µmol/L, mmHg, %). Train on real SI units (or export your exact scaler and unit conventions) so your Stage 2 LLM can pass natural-language lab values cleanly.
- **Keep probabilities calibrated:** Avoid `class_weight="balanced"` if you display probabilities—it inflates risk estimates. Train unweighted (or calibrate) and tune your screening threshold instead.

### 5.3 Wrapping Your Exported Stage 1 ML Model as a Tool

Wrap model loading (whether a joblib pipeline or a lightweight JSON weights artifact) and Pydantic feature validation in a small module so the LLM always passes clean, range-checked covariates. Specify exact Canadian SI units (mmol/L, µmol/L, %, mmHg) in every `Field(description=...)` and return `imputed_fields` (plus optional per-feature `top_drivers`) so the LLM can explain why a patient's risk is elevated:

PYTHON · ML_MODEL_TOOL.PY

```python
# ml_model_tool.py
import os, joblib
from pydantic import BaseModel, Field

MODEL_PATH = os.getenv("EXPORTED_MODEL_PATH", "./models/stage1_model.joblib")
_MODEL = None

def _load_model():
    global _MODEL
    if _MODEL is None:
        _MODEL = joblib.load(MODEL_PATH)
    return _MODEL

class PatientFeatures(BaseModel):
    """Replace fields with the exact feature schema exported from your Stage 1 model."""
    age: int = Field(ge=0, le=120)
    glucose_mmol_l: float = Field(ge=0.0, description="Latest blood glucose (mmol/L)")
    hba1c_pct: float | None = Field(default=None, description="Recent HbA1c (%) if available")
    egfr: float | None = Field(default=None, description="Estimated GFR (mL/min/1.73m2)")
    systolic_bp: int | None = Field(default=None, description="Latest systolic BP (mmHg)")

def run_stage1_prediction(features: dict) -> dict:
    """Validate extracted clinical covariates and run the exported Stage 1 ML model locally."""
    parsed = PatientFeatures.model_validate(features)
    model = _load_model()

    # Match the exact feature order & preprocessing used in Stage 1
    X = [[
        parsed.age,
        parsed.glucose_mmol_l,
        parsed.hba1c_pct if parsed.hba1c_pct is not None else 7.0,
        parsed.egfr if parsed.egfr is not None else 90.0,
        parsed.systolic_bp if parsed.systolic_bp is not None else 120,
    ]]
    proba = float(model.predict_proba(X)[0][1]) if hasattr(model, "predict_proba") else None
    pred = model.predict(X)[0]

    return {
        "prediction": pred.item() if hasattr(pred, "item") else pred,
        "probability": round(proba, 4) if proba is not None else None,
        "validated_features": parsed.model_dump(),
        "imputed_fields": [k for k, v in parsed.model_dump().items() if v is None],
    }
```

PYTHON · COHERE TOOL DEFINITION

```python
TOOLS = [{
    "type": "function",
    "function": {
        "name": "run_stage1_prediction",
        "description": "Run the exported Stage 1 ML model on extracted patient covariates.",
        "parameters": PatientFeatures.model_json_schema(),
    },
}]
```

### 5.4 Minimal Cohere ClientV2 Reference Snippets

PYTHON · TOOL CALLING, CHAIN-OF-THOUGHT & 429 BACKOFF

```python
import json, os, time, cohere
from cohere.errors import TooManyRequestsError

co = cohere.ClientV2()
MODEL = os.environ["COHERE_CHAT_MODEL"]

def extract_parts(content):
    """Extract both final text and native chain-of-thought (e.g., on north-internal-experimental)."""
    texts = [c.text for c in (content or []) if c.type == "text"]
    thoughts = [c.thinking for c in (content or []) if c.type == "thinking"]
    return "\n".join(texts).strip(), "\n".join(thoughts).strip()

for step in range(4):  # cap tool loops; omit tools on the final step to force synthesis
    kwargs = {"model": MODEL, "messages": messages}
    if step < 3:
        kwargs["tools"] = TOOLS
    res = co.chat(**kwargs)  # wrap in TooManyRequestsError retry with time.sleep(2 ** attempt)
    text, thought = extract_parts(res.message.content)
    messages.append(res.message.model_dump(exclude_none=True))  # JSON/LangGraph-safe
    if not res.message.tool_calls:
        break
    for tc in res.message.tool_calls:
        out = run_stage1_prediction(json.loads(tc.function.arguments or "{}"))
        messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(out)})
```

PYTHON · STRUCTURED JSON OUTPUT (VIA PYDANTIC)

```python
res = co.chat(
    model=MODEL,
    messages=messages,
    response_format={"type": "json_object", "json_schema": YourOutputModel.model_json_schema()},
)
text = "\n".join(c.text for c in res.message.content if c.type == "text")
parsed = YourOutputModel.model_validate_json(text)
```

PYTHON · NATIVE GROUNDED CITATIONS (DOCUMENTS=)

```python
res = co.chat(
    model=MODEL,
    messages=[{"role": "user", "content": user_query}],
    documents=[{"id": d["id"], "data": {"source": d["source"], "text": d["text"]}} for d in top_docs],
)
text = "\n".join(c.text for c in res.message.content if c.type == "text")
print(text)  # res.message.citations contains cited spans and source IDs
```

### 5.4 (cont.) Clinical Guidelines RAG & Bounded Web Search

> **CANADIAN CLINICAL PRACTICE GUIDELINES**
> Specific recommended Canadian clinical practice guideline chapters will be provided alongside your challenge track prompt. When indexing guideline PDFs/pages locally with Chroma, use `chromadb.PersistentClient(path="./.chroma_db")` and skip re-embedding when `collection.count() > 0` to conserve shared Embed quota.

PYTHON · EMBEDDINGS & RERANK (CLINICAL GUIDELINES)

```python
# 1. Index documents once with input_type="search_document"
doc_embs = co.embed(
    model=os.getenv("COHERE_EMBED_MODEL", "embed-v5.0-pro"),
    texts=chunks, input_type="search_document", embedding_types=["float"],
).embeddings.float_

# 2. Embed user queries with input_type="search_query" (not "search_document")
query_emb = co.embed(
    model=os.getenv("COHERE_EMBED_MODEL", "embed-v5.0-pro"),
    texts=[user_query], input_type="search_query", embedding_types=["float"],
).embeddings.float_[0]

# 3. Retrieve wider candidates (e.g., top 8 from Chroma), then rerank to top 3
ranked = co.rerank(
    model=os.getenv("COHERE_RERANK_MODEL", "rerank-v5.0-pro"),
    query=user_query, documents=candidate_texts, top_n=3,
)
top_docs = [candidate_docs[r.index] for r in ranked.results]
```

**Bounded Clinical Web Search with Exa (Optional — $0 Free Tier, No Card Required):** Grab a free key at dashboard.exa.ai/api-keys ($10 of free credits by default). Use exa-py v2's `exa.search(..., type="lite", contents={"highlights": True})` (~2,500 free searches; older `search_and_contents` / `num_sentences` params are deprecated), always restrict `include_domains` to trusted medical sites, and never include patient-identifying details in queries.

PYTHON · BOUNDED MEDICAL WEB SEARCH (EXA)

```python
# pip install exa-py   |   export EXA_API_KEY="<your-free-exa-key>"
import os
from exa_py import Exa

def search_web_medical_guidelines(query: str, top_k: int = 3) -> list[dict]:
    if not os.getenv("EXA_API_KEY"):
        return []  # fall back cleanly to local guidelines when unset
    res = Exa().search(
        query, type="lite", num_results=top_k,
        include_domains=[
            "canada.ca", "pubmed.ncbi.nlm.nih.gov",
            "diabetes.ca", "ccs.ca",
        ],
        contents={"highlights": True},
    )
    return [
        {"title": r.title, "url": r.url, "excerpt": " … ".join(r.highlights or [])}
        for r in res.results
    ]
```

## 06 · Evaluation & Support: Demos, Evaluation Focus & Troubleshooting

**DEMO & JUDGING FORMAT**

- **Standardized Test Cases:** Standardized synthetic unstructured hospital admission notes will be provided for each track so all teams demo on the same inputs with zero PHI exposure.
- **Demo Flow:** All 10 teams demo on Friday afternoon (Dec 11), followed by judge deliberation to select the winners.

### 6.1 High-Level Evaluation Focus

Exact judging rubric and scoring details will be shared by the organizers at kickoff. Plan your build around four core themes:

- **01 · CLINICAL IMPACT:** Potential to improve patient outcomes, reduce complications, save clinician time, or improve resource utilization.
- **02 · PREDICTION TASK QUALITY:** Soundness and performance of your Stage 1 ML solution against the track benchmark (avoiding data leakage or calibration pitfalls).
- **03 · USE OF COHERE CAPABILITIES:** Cohesive, smart use of Cohere models and features (tool use, grounded retrieval/citations, structured outputs, agentic workflows) beyond a basic chat wrapper.
- **04 · CREATIVITY, ORIGINALITY & AMBITION:** Fresh framing, thoughtful clinical UX, and non-obvious combinations of features.

### 6.2 Common Gotchas & FAQ

- **`AttributeError` on `res.message.content[0].text`?** Thinking models (such as `north-internal-experimental`) return thinking blocks before text. Filter `c.type == "text"` for answers (and `c.type == "thinking"` for chain-of-thought).
- **Serialization error in LangGraph / JSON?** Call `res.message.model_dump(exclude_none=True)` before appending assistant messages to state.
- **Getting HTTP 429?** Retry `TooManyRequestsError` with exponential backoff, persist Chroma embeddings on disk (`PersistentClient`), and avoid tight parallel loops.
- **Model ID error or missing citations?** Call `cohere.ClientV2()` directly rather than `langchain-cohere`.
- **Missing labs in a clinical scenario?** Make optional features nullable in `PatientFeatures` and return `imputed_fields` so the LLM surfaces caveats explicitly.
- **Stage 1 model fails to load or outputs odd probabilities?** Prefer portable JSON weights (or XGBoost JSON / ONNX) over `joblib`, verify raw SI units (not 0–1 normalized tables), and avoid `class_weight="balanced"`.
