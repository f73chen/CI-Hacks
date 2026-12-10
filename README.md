# CI-Hacks

The team repo for the Canada-India AI Hackathon, Dec 10 to 11, 2026, at Cohere in Toronto.

## Start here

New to the repo? Read the [pre-kickoff orientation](docs/research/pre-kickoff-orientation.md) first. It takes about 5 minutes and covers what the team is building, what's known so far, and what the team needs to decide.

You don't need to read the rest of the research. It's background Grace collected before kickoff, not decisions, and AI assistants read it when a task needs it. If you want more on a topic, [docs/README.md](docs/README.md) lists each doc with what it covers and which sections to read first.

[DECISIONS.md](DECISIONS.md) lists what the team has agreed and what's still open.

## Setup

1. Install Python 3.10 or newer.
2. Set your own event key so every new terminal has it, then open a new terminal.
   - macOS or Linux: add `export CO_API_KEY="your-key"` to your shell profile, for example ~/.zshrc.
   - Windows: run `setx CO_API_KEY "your-key"`.

   Never paste the key into chat or code, and never commit it. [.env.example](.env.example) lists the other variables.
3. In the new terminal, clone the repo and go into it. Then create a virtual environment, activate it, and install the packages:

   ```sh
   python3 -m venv .venv              # Windows: py -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

4. Check your key:

   ```sh
   python scripts/smoke_test.py
   ```

   It sends a few small requests to check chat, fast chat, embed, rerank, and translation, and prints OK or FAIL with the response time. It doesn't test Parse or Transcribe. Every team shares the embed and rerank limits, so run it once instead of in a loop.

In every new terminal, activate the environment again before running anything.

## Rules

- Nothing about individual patients leaves HDN, from either dataset. That means no rows, notes, screenshots, or copies, and nothing pasted into Cohere, Claude Code, Codex, or any other AI tool. The synthetic heart-attack data counts too.
- Only these may leave HDN: the trained model and its feature schema, summary results such as metrics or feature importances, and package version numbers.
- No attempt to identify anyone, and no linking the data with other datasets.
- No calls to Cohere or any other LLM API from inside HDN.
- Use HDN only during the scheduled hacking hours.
- Test Stage 2 only on the organizers' synthetic demo notes or on text you make up.
- Don't push to this repo from HDN. Write Stage 1 code here and copy it in.
- Keep your key in an environment variable. Git ignores .env files.

## AI assistants

Claude Code reads [CLAUDE.md](CLAUDE.md), which loads [AGENTS.md](AGENTS.md) and [DECISIONS.md](DECISIONS.md). Codex reads AGENTS.md directly. AGENTS.md has the event facts, the rules, and notes on Cohere's API, so every assistant works from the same instructions. Start Claude Code from the repo root, so it loads the project settings that keep it from reading key files.

## Layout

```
README.md              setup and rules (this file)
AGENTS.md              instructions for AI assistants
CLAUDE.md              loads AGENTS.md and DECISIONS.md for Claude Code
DECISIONS.md           what the team decided, and what's still open
docs/
  README.md            index of the docs
  official/            organizer material: the Cohere handbook, the event page, and the judging rubric
  research/            background research from before kickoff (not decisions)
  code-inspiration.md  links to official Cohere examples
stage1/                Stage 1 code to copy into HDN
models/                the exported model and its feature schema
data/demo-notes/       the organizers' synthetic demo notes (the only data files git tracks)
scripts/               smoke_test.py
```

The Stage 2 app gets its own folder once the team picks a framework.
