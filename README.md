# CI-Hacks

The team repo for the Canada-India AI Hackathon, Dec 10 to 11, 2026, at Cohere in Toronto.

## Run the demo

The demo is the mock-up in [glycoguard-issue-pack/](glycoguard-issue-pack/), served by a small Python server. The Doctor view runs on real code: it reads the note, scores the risk, applies the medicine rules, and looks up the guideline sections. Do the [Setup](#setup) below once.

There are two branches:

| Branch | What you see |
|---|---|
| `main` | The doctor view only |
| `nurse-view` | The doctor view, the nurse list and the bedside card |

**Doctor view (`main`):**

```sh
git checkout main
cd glycoguard-issue-pack
../.venv/bin/python server.py        # Windows: ..\.venv\Scripts\python server.py
```

**All three views (`nurse-view`):**

```sh
git checkout nurse-view
cd glycoguard-issue-pack
../.venv/bin/python server.py        # Windows: ..\.venv\Scripts\python server.py
```

Either way, open http://localhost:8000/ and press "Read note and build plan". On `nurse-view`, the tabs at the top switch between Doctor, Nurse, Bedside and All three. If the port is taken, start it with `PORT=8001` in front. After switching branches, stop the server (Ctrl+C), start it again and reload the page.

To open the nurse list or the bedside card on a phone or a second laptop on the same wifi, start the server with `HOST=0.0.0.0` in front and open `http://<this laptop's address>:8000/` there. The screens stay in step through the server, and restarting it clears the plan.

Building your own nurse or bedside screen? [docs/nurse-handoff.md](docs/nurse-handoff.md) has what the doctor view publishes (`GET /api/plans`) and how to send events back (`POST /api/event`). Both work on either branch.

The Gupta note works with no key, because its reading is saved. Two things are optional:

- **Guideline sections in each "Why" dropdown.** Build the search index once. It downloads the four Diabetes Canada chapters to your laptop and isn't in git.

  ```sh
  cd glycoguard-issue-pack
  ../.venv/bin/pip install beautifulsoup4
  ../.venv/bin/python -m rag.build_index               # with Cohere: needs a working CO_API_KEY
  RAG_FAKE=1 ../.venv/bin/python -m rag.build_index    # or offline word matching, no key
  ```

- **Reading a note other than Mrs. Gupta's.** Start the server from a terminal where `CO_API_KEY` is set. While a key isn't working, `GROQ_API_KEY` is a temporary stand-in for reading notes and for picking the guideline section. Switch back to Cohere before judging. Only the organizers' synthetic notes or made-up text, never anything from HDN.

Run the tests:

```sh
cd app/doctor_backend && ../../.venv/bin/python -m unittest
cd ../../glycoguard-issue-pack && ../.venv/bin/python -m unittest tests.test_server && node mockup/logic.test.js
```

To put it on Vercel, run `npx vercel` from the repo root and keep the root directory as `./`. Guideline search is off there, because the index isn't uploaded.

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
