# Code Inspiration (for Claude Code)

References, not code to copy. Where anything here differs from the hackathon handbook ([official/cohere-technical-handbook.md](official/cohere-technical-handbook.md), or the PDF next to it), follow the handbook. Nothing here implies a design choice. Open decisions are listed in [DECISIONS.md](../DECISIONS.md).

## Live Cohere docs inside Claude Code

- **The server:** Cohere's docs site runs an MCP server for AI coding clients at `https://docs.cohere.com/_mcp/server`. It provides read-only search and fetch tools over the docs.
- **Adding it:** `claude mcp add --transport http cohere-docs https://docs.cohere.com/_mcp/server`. The default (local) scope only applies in the folder you add it from, and it stays private to you. Add `--scope user` to make it available in all your projects, or `--scope project` to share it with the team through a committed `.mcp.json` that each person approves on first use. Its questions go to Cohere's docs site, so keep them generic. Check it with `claude mcp list`, or `/mcp` inside Claude Code.
- **Hackathon models:** the handbook says `north-internal-experimental` and `north-small-translate-1.0` are experimental models made available only for this event. Cohere's public docs do have a `north-small-translate-1.0` page, but the event version may differ, so use the handbook for both.

## Cohere official references

| What | Link | Notes |
|---|---|---|
| Cookbooks hub | https://docs.cohere.com/page/cookbooks | Index of agent, RAG, and search examples |
| Tool use overview (v2) | https://docs.cohere.com/v2/docs/tool-use-overview | One full round trip with citations. Uses `ClientV2` |
| Tool use patterns | https://docs.cohere.com/v2/docs/tool-use-usage-patterns | Parallel and multi-step calls, and `tool_choice` (Command R7B and newer only, so test on the hackathon models) |
| Structured outputs | https://docs.cohere.com/docs/structured-outputs | JSON mode and `strict_tools` (v2 only). Its examples use `"schema"`; the v2 SDK and the handbook use `"json_schema"` |
| Agentic RAG tutorial | https://docs.cohere.com/docs/agentic-rag | Retrieval as a tool, with citations |
| Building an agent | https://docs.cohere.com/docs/building-an-agent-with-cohere | Tool definitions, the loop, citations. Uses `ClientV2` |
| Basic tool use cookbook | https://docs.cohere.com/page/basic-tool-use | Uses the v1 `cohere.Client`. Translate it to `ClientV2` |
| Agentic multi-stage RAG cookbook | https://docs.cohere.com/page/agentic-multi-stage-rag | Also v1. Translate it |
| v1 to v2 migration guide | https://docs.cohere.com/docs/migrating-v1-to-v2 | For translating older examples |
| Current notebooks repo | https://github.com/cohere-ai/cohere-developer-experience | Official notebooks, including `notebooks/agents/` |
| Old notebooks repo | https://github.com/cohere-ai/notebooks | Archived in January 2025. Its notebooks moved to the repo above |

## Interfaces

The handbook leaves the UI framework open and names Streamlit, Gradio, FastAPI with HTML, and Next.js as examples. Claude Code can scaffold any of them, so pick based on the team's decision and skills.

## Gotchas (from the handbook and Cohere's docs)

- **Schema warm-up:** structured outputs are slower for the first few requests with each new schema, in both JSON and tools modes. Warm up every schema and tool set before the demo.
- **Thinking blocks:** thinking models return thinking blocks before the text. Filter content by `type == "text"`.
- **Rate limits:** embed and rerank limits are shared across the event. Back off and retry on HTTP 429, cache embeddings, and avoid tight parallel loops.
- **Old examples:** code that uses `cohere.Client` (v1) needs translating to `ClientV2`.
- **No langchain-cohere:** the handbook recommends calling `ClientV2` directly, which preserves native citations and structured outputs and avoids problems with the hackathon's private model IDs.
