# timskills

Agent skills I use every day, for Claude Code, Codex and any other agent that reads `SKILL.md`.

| Skill | What it does | Needs |
|---|---|---|
| [gemini](skills/gemini/SKILL.md) | Reads images, and generates or edits them | [Gemini API key](https://aistudio.google.com/apikey) |
| [mistral](skills/mistral/SKILL.md) | OCRs images and scanned PDFs into Markdown, with tables and figures | [Mistral API key](https://console.mistral.ai/api-keys) |

Both run on [uv](https://docs.astral.sh/uv/), which installs their Python dependencies on the first
run. Both send the files you give them to the provider, so keep confidential documents out.

## Install

```sh
npx skills add timscave/timskills
```

Or copy a folder from `skills/` into `~/.claude/skills/`.

Then set the key for each skill you use:

```sh
export GEMINI_API_KEY=...
export MISTRAL_API_KEY=...
```

A `.env` file in the skill's `references/` folder works too. Copy `.env.example` to start one.

## Use

Ask your agent in plain words:

- "What error does this screenshot show?"
- "Draw a minimalist dumbbell icon, navy on white."
- "OCR this receipt."

## Also recommended

Not mine, and not included here. Install it from its own repo:

- [humanizer](https://github.com/blader/humanizer) by Siqi Chen: rewrites AI-sounding text so it reads
  like a person wrote it. MIT.

## License

[AGPL-3.0-only](LICENSE). Copyright (c) 2026 Mouhcine Toumi.
