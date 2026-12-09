@AGENTS.md
@DECISIONS.md

# Claude Code notes

- Start Claude Code from the repo root. Its project settings (.claude/settings.json) only load from the folder a session starts in.
- Those settings block reading .env, every .env.* file (including .env.example), and .envrc. Don't work around the block, for example with grep -r or a script that opens them. The variable names are in AGENTS.md section 4.
- The two files above load in every session. Codex reads AGENTS.md directly, so keep shared instructions there instead of here.
- The research docs are long. Read the sections a task needs instead of whole files.
