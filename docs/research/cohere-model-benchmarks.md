# Cohere Model Benchmarks

> Background research by Grace, Dec 9, before kickoff. Not yet discussed or agreed by the team. Options and examples are illustrative, and the challenge statement and rubric may change what applies.

**Read sections 1 and 2 first (about 4 minutes). The rest is reference.**

Public evidence on the Cohere models listed in the hackathon handbook, as of December 9, 2026. Independent results are weighted above Cohere's own, and opinions lowest. Vendor-reported results are marked as such.

---

## 1. Key points

- **Command A+** (`command-a-plus-05-2026`):
  - It scored 80.7% on an independent tool-use benchmark (τ²-Bench Telecom).
  - It had the best non-hallucination rate at launch (86%), partly by declining to answer. Its accuracy on the same knowledge test was 9.83%.
  - It ranks near the bottom on two independent clinical benchmarks: 108th of 112 models on writing SOAP notes from doctor-patient conversations, and 110th of 110 on ICD-10 coding (Vals, December 2026).
  - On Artificial Analysis's current general index, it's at the low end of large open-weights models.
- **`north-internal-experimental`:** not public. Its nearest public relative is a small coding model, so results may not carry over.
- **Embed v5** (`embed-v5.0-pro`):
  - Cohere reports it leading on visual document retrieval.
  - In public MTEB results data, it ranked 3rd of 241 on a medical retrieval set (CUREv1) and mid-pack on patient questions (ChatDoctor). It was in the top 15 for Hindi and Bengali retrieval.
  - Those ranks were computed by our research agent from the public data.
- **Rerank v5** (`rerank-v5.0-pro`) **and Parse** (`parse-v5.0`):
  - Only Cohere's own benchmarks exist for either.
  - Parse's results put it slightly below frontier models, at much lower cost.
  - None of Parse's nine stable languages is an Indian language.
- **North Small Translate** (`north-small-translate-1.0`):
  - Cohere reports strong automatic scores. It placed mid-table in the WMT26 human evaluation, with an average rank of 18.3 of 46 entries.
  - The public docs list Hindi, Punjabi, Urdu, Tamil, and Bengali, but no independent Indian-language test was found.
- **Transcribe** (`cohere-transcribe-03-2026`):
  - It led the Open ASR leaderboard at release and has since been overtaken, including by Cohere's own Transcribe 2.0.
  - It's mid-pack on medical terms.
  - It supports 14 languages, none of them Indian, and doesn't label speakers.

## 2. What this could mean (inference, for discussion)

- **Clinical judgement:** steps that rely on the LLM's own clinical judgement would lean on Command A+'s weakest public results. Steps that extract, call tools, and cite retrieved text lean on its stronger ones. That pattern matches the handbook's baseline flow, where the Stage 1 model makes the prediction and the guidelines ground the advice.
- **Extraction:** test it on the synthetic notes early, including negations, units, and missing values.
- **Retrieval:** Embed v5 looks competitive for finding guideline passages. Rerank's advantage is vendor-reported only, so a quick check on the guideline chapters would tell.
- **Indian languages:** check the quality of any Indian-language output and label it, since no independent test exists.
- **Voice input:** it would be English-only with the hackathon's Transcribe model.

## 3. Per-model detail

V = Cohere-reported. I = independent. I\* = independent leaderboard, as quoted by Cohere.

**Command A+** (218B mixture-of-experts, 25B active)

| Benchmark | Result | Compared with | Type | Date |
|---|---|---|---|---|
| τ²-Bench Telecom (tool use) | 85% | Command A Reasoning 37% | V | May 2026 |
| τ²-Bench Telecom | 80.7% | — | I | Dec 2026 |
| AA-Omniscience non-hallucination rate | 86.14% (accuracy 9.83%) | Best at launch | I | Dec 2026 |
| IFBench (instruction following) | 73.9% | — | I | Dec 2026 |
| Artificial Analysis Intelligence Index v5.0.2 | 6; ranked 37 of 37 | Large open-weights median 24 | I | Dec 2026 |
| Vals MedScribe (SOAP notes from conversations) | 55.68%; 108th of 112 | Leader 91.43% | I | Dec 3, 2026 |
| Vals MedCode (ICD-10 coding) | 19.72%; 110th of 110 | Leader 63.57% | I | Dec 3, 2026 |

It supports 48 languages, including Hindi, Bengali, Punjabi, Tamil, and Urdu.

**`north-internal-experimental`**
- There's no public model with this name.
- Its nearest public relative, North Mini Code (30B, 3B active), is a fast coding model.
- North Mini Code's independent tool-use (37.4%) and non-hallucination (16.5%) scores are far below Command A+'s.
- The hackathon model may differ.

**Embed v5**

| Benchmark | Result | Compared with | Type | Date |
|---|---|---|---|---|
| ViDoRe V3 (visual document retrieval) | 85.8 | Voyage 4 Large 83.7; Gemini Embedding 2 83.2 | V | Sep 2026 |
| MTEB CUREv1 (medical retrieval, English) | 0.686; 3rd of 241 | Ranked by our research agent | I | Dec 2026 snapshot |
| MTEB ChatDoctor retrieval | 0.618; 55th of 122 | Embed v4 0.725 | I | Dec 2026 snapshot |
| MTEB MIRACL Hindi / Bengali | 9th of 235 / 13th of 236 | Ranked by our research agent | I | Dec 2026 snapshot |

**Rerank v5**

| Benchmark | Result | Compared with | Type | Date |
|---|---|---|---|---|
| BRIGHT (reasoning-heavy retrieval) | 82.2 | 5.8 points above Voyage Rerank 3 | V | Oct 2026 |
| 46 retrieval datasets | Best on 39 | Voyage Rerank 3; Qwen3-Reranker-8B | V | Oct 2026 |

The metric used is one Cohere developed itself. No independent benchmark was found.

**Parse**

| Benchmark | Result | Compared with | Type | Date |
|---|---|---|---|---|
| ParseBench | 79.2 | GPT-5.5 84.4; Gemini 3.5 Flash 81.8; LlamaParse 78.3; Mistral OCR 4 74.5 | V | Aug 2026 |

The price is $1.50 per 1,000 pages. A third-party listing marks the ParseBench result as self-reported and unverified.

**North Small Translate**

| Benchmark | Result | Compared with | Type | Date |
|---|---|---|---|---|
| WMT26 test, scored by an LLM judge | 83.6 | DeepL 81.4; Google 68.2 | V | Sep 2026 |
| WMT24++ (xCOMET-XL) | 80.6 | DeepL 81.8; Google 80.8 | V | 2026 |
| WMT26 human evaluation | Average rank 18.3 of 46 | Gemini 3.1 Pro 4.8; GPT-5.5 8.6 | I (the findings paper's first author is at Cohere) | Oct 2026 |

WMT26 included no Indian-language pairs.

**Transcribe**

| Benchmark | Result | Compared with | Type | Date |
|---|---|---|---|---|
| Open ASR, average word error rate at release | 5.42%, ranked 1st | ElevenLabs v2 5.83%; Whisper v3 7.44% | I\* | Mar 2026 |
| Open ASR v1.18.0 | 6.72% | Transcribe 2.0 4.97%; Whisper v3 8.24% | I\* | Dec 2026 |
| Artificial Analysis word error rate | 4.57% | Best 1.73% | I | Dec 2026 |
| PriMock57 (medical-term error rate) | 4.32%; 19th of 42 | Deepgram Nova-3 Medical 3.17% | I | Apr 2026 |
| Text output on non-speech audio | 48.71% of the time | Transcribe 2.0 0% | V | Dec 2026 |

## 4. Gaps

- **Command A+:** apart from τ²-Bench, no independent tool-use result was found, and there's no citation benchmark.
- **Rerank v5 and Parse:** no independent benchmarks.
- **Indian languages:** no independent evidence for Indian-language translation, and Transcribe doesn't support them.
- **Medical results:** none found for translation, parsing, or reranking.
- **Live leaderboards:** the Open ASR, BFCL, and LMArena pages didn't load during research, so the Open ASR figures are as Cohere quotes them.

## Opinions (lowest weight)

- Analysts quoted by VentureBeat advised testing Parse on your own hard documents (August 2026).
- In one developer's small, undated test, Transcribe did worse than Whisper on phone audio and on audio that switches between languages.

## Sources

- Vals MedScribe: https://www.vals.ai/benchmarks/medscribe
- Vals MedCode: https://www.vals.ai/benchmarks/medcode
- Artificial Analysis, Command A+: https://artificialanalysis.ai/models/command-a-plus
- Artificial Analysis, Command A+ launch article: https://artificialanalysis.ai/articles/cohere-launches-open-weights-model-command-a-more-than-a-year-since-the-command-a-release
- Cohere, Command A+ announcement: https://cohere.com/blog/command-a-plus
- Command A+ model card: https://huggingface.co/CohereLabs/command-a-plus-05-2026-bf16
- Artificial Analysis, North Mini Code: https://artificialanalysis.ai/models/north-mini-code
- Cohere model list: https://docs.cohere.com/docs/models
- Cohere, Embed 5 announcement: https://cohere.com/blog/embed-5
- MTEB results dataset: https://huggingface.co/datasets/mteb/results
- Cohere, Rerank 5 announcement: https://cohere.com/blog/rerank-5
- Cohere, Parse announcement: https://cohere.com/blog/parse
- Cohere Parse docs: https://docs.cohere.com/docs/parse
- ParseBench listing: https://llm-stats.com/benchmarks/parsebench
- Cohere, North Small Translate announcement: https://cohere.com/blog/north-small-translate
- North Small Translate paper: https://arxiv.org/pdf/2609.13916
- North Small Translate docs: https://docs.cohere.com/docs/north-small-translate-1.0
- WMT26 findings: https://aclanthology.org/2026.wmt-main.48.pdf
- Cohere Transcribe release: https://huggingface.co/blog/CohereLabs/cohere-transcribe-03-2026-release
- Cohere Transcribe 2.0 model card: https://huggingface.co/CohereLabs/cohere-transcribe-2.0
- Cohere Transcribe docs: https://docs.cohere.com/docs/transcribe
- Artificial Analysis, Cohere Transcribe: https://artificialanalysis.ai/speech-to-text/models/cohere-transcribe
- Omi Health medical speech-to-text evaluation: https://raw.githubusercontent.com/Omi-Health/medical-STT-eval/c0e6c11528ec150f5ff98627f8e86c2d6e731c33/README.md
- VentureBeat on Parse (opinion): https://venturebeat.com/ai/cohere-parse-5-loses-the-benchmark-on-points-it-wins-on-cost-per-page
