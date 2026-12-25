---
name: gemini
description: >-
  Read images and generate images with Google's Gemini API, through one small CLI. Use SEE to understand an image: "ask Gemini what's in this screenshot", "describe this image", "read the text in this image", "caption this", "compare these screenshots". Use DRAW to create or edit one: "generate / draw / create an image of ...", "make an illustration / logo / icon of ...", "edit this image", "use these images as references". Needs a GEMINI_API_KEY and sends the images to Google.
license: AGPL-3.0-only
---

# gemini: read and generate images

One Python CLI for Google's Gemini API, with three subcommands:

- **`see`** — pass one or more local images (+ an optional context prompt) to Gemini and get back a **text description / extracted information**.
- **`draw`** — send a text prompt (+ optional reference images) to Gemini's image model and get back a **new image**.
- **`models`** — list the models your key can actually use, annotated by capability, so you never have to remember names. Run this first when unsure which model to pass.

One SDK (`google-genai`), one client. The two paths differ only in the model string and whether the response is read as text or as an image.

The CLI lives at `references/gemini_cli.py`. Run it with `uv`.

> Throughout, `<skill>` is the absolute path to this skill folder, the one that contains this `SKILL.md`. Put the real path in when you run a command. Commands work from any directory, so relative paths resolve against where you are.

---

## One-time setup

```bash
cp -n <skill>/references/.env.example <skill>/references/.env   # then paste your GEMINI_API_KEY
```

Needs [uv](https://docs.astral.sh/uv/). It installs the Python dependencies on the first run.

Get a key from Google AI Studio: https://aistudio.google.com/apikey

The key is read from `references/.env` (git-ignored) or from the `GEMINI_API_KEY` / `GOOGLE_API_KEY` environment variable. **Never commit the key** — only `.env.example` is tracked.

If a key is already set, skip straight to the capability sections.

---

## See — describe / read an image

```bash
uv run --project <skill>/references <skill>/references/gemini_cli.py see <image-path> [<image-path> ...] --prompt "<your question / context>"
```

- The model's answer is printed to **stdout** — capture it.
- `--prompt` is optional; it defaults to `"Describe this image in detail."`. Pass it whenever you have specific context ("Is the submit button disabled in this screenshot?", "Read the handwriting", "What product is this?").
- Multiple image paths are allowed in one call (e.g. compare two screenshots).
- Override the model with `--model` (see the table below).

Example:

```bash
uv run --project <skill>/references <skill>/references/gemini_cli.py see ~/shots/login.png --prompt "What error message is shown and which field is highlighted?"
```

> You can also `Read` an image yourself with the built-in tool. Reach for Gemini's `see` when you want a second/specialized read, want to offload a large batch, or specifically need Gemini's interpretation.

---

## Draw — generate / edit an image

```bash
uv run --project <skill>/references <skill>/references/gemini_cli.py draw "<prompt>" [--ref <image-path> ...] [--aspect <ratio>] [--out <path.png>]
```

- Saves the image and prints its **path** to stdout. `--out` defaults to `./gemini-output.png` (auto-suffixed `-1`, `-2`… if it already exists). The extension follows the format Gemini returns, so a `.png` request can be saved as `.jpg`: use the printed path.
- `--ref` is repeatable — pass reference / character / style images to condition or edit (up to 14 total).
- `--aspect` sets the output aspect ratio (e.g. `16:9`, `1:1`, `9:16`). **Optional** — omit it to let the model decide (and convey ratio via the prompt wording). Accepted ratios: `1:1 · 2:3 · 3:2 · 3:4 · 4:3 · 4:5 · 5:4 · 9:16 · 16:9 · 21:9`. The newer image models (flash `gemini-3.1-flash-image`, pro `gemini-3-pro-image`) honor it; for a ratio outside this set, pick the nearest and crop in post.
- Default draw model is **`gemini-3.1-flash-image`** (flash). Use the pro image model only when the user asks for higher quality — pass `--model gemini-3-pro-image`.

**Always `Read` the produced image afterward to visually confirm it matches the request**. If it's wrong, refine the prompt and re-run.

Examples:

```bash
# text -> image (square)
uv run --project <skill>/references <skill>/references/gemini_cli.py draw "a minimalist line-art dumbbell icon, navy on white" --aspect 1:1 --out /tmp/icon.png

# image(s) + text -> new image
uv run --project <skill>/references <skill>/references/gemini_cli.py draw "put this product on a marble countertop, soft daylight" --ref ~/product.png --out /tmp/scene.png
```

---

## Models — listing and reference

Don't guess model names. **List what your key can actually use:**

```bash
uv run --project <skill>/references <skill>/references/gemini_cli.py models              # gemini-* models, grouped DRAW first then SEE
uv run --project <skill>/references <skill>/references/gemini_cli.py models --filter draw   # only image-generation models
uv run --project <skill>/references <skill>/references/gemini_cli.py models --filter see    # only text/vision models
uv run --project <skill>/references <skill>/references/gemini_cli.py models --all           # include imagen, embeddings, etc.
```

Output is annotated: **DRAW** = image generation (the "Nano Banana" family), **SEE** = text/vision (every SEE model also accepts images). Pass any listed name with `--model`.

Sensible defaults (overridable any time):

| Path | Default | Good alternatives |
|------|---------|-------------------|
| `see` | `gemini-3.5-flash-lite` (cheap/fast) | `gemini-3.8-flash` (smarter), `gemini-3.1-pro-preview` (hard reasoning) |
| `draw` | `gemini-3.1-flash-image` "Nano Banana 2" (flash) | `gemini-3-pro-image` "Nano Banana Pro" (studio quality, best text), `gemini-nano-banana-3` (newest) |

Use the flash image model by default. Switch to a pro/other model only when the user asks. If a default ever 404s, run `models` and pass a current name with `--model` (or update the constant in `gemini_cli.py`).

---

## Rules

- **Key stays secret.** It lives only in git-ignored `references/.env` (or an env var). Never echo it, never write it into `SKILL.md` or a tracked file.
- **Model names drift.** The defaults are constants at the top of `gemini_cli.py` (`SEE_MODEL`, `DRAW_MODEL`). If a model returns `404 NOT_FOUND`, run `gemini_cli.py models` to see live names, then pass a working one with `--model` (or update the constant).
- **Surface errors.** The CLI prints Gemini's error verbatim to stderr and exits non-zero — relay what it says rather than guessing.
- **Confirm draws visually.** After `draw`, `Read` the image before reporting success.
