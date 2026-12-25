---
name: mistral
description: >-
  OCR images and scanned PDFs into clean Markdown (text, tables, headings) plus any embedded figures, with Mistral's OCR API. Use for "OCR this", "extract the text from this scan / screenshot / photo", "read this receipt / form / invoice / handwriting", or when a local parser returns empty or garbled text because the document has no text layer. For ordinary digital documents (PDF with a text layer, docx, pptx, xlsx, html, csv), try a free offline parser first. Needs a MISTRAL_API_KEY and sends the file to Mistral.
license: AGPL-3.0-only
---

# mistral: OCR to Markdown

One Python CLI for Mistral's API, with one subcommand:

- **`ocr`** — pass a local **image** / **scanned PDF** (or a URL) to Mistral's Document AI and get back clean **Markdown** (text, tables, headings), plus any **embedded figures** saved alongside.

> **Routing — this is the second parser, not the first.** For any document that has a real text layer (digital PDF, `.docx`, `.pptx`, `.xlsx`, `.html`, `.csv`, `.epub`), use a local parser instead, such as Microsoft's [`markitdown`](https://github.com/microsoft/markitdown): it is offline, free and instant, where this skill costs an API call and uploads the file. Come here when markitdown returns **empty or near-empty text** (under ~50 characters per page — that means a scan), when the output is **garbled**, when the source is a **photo / screenshot / scanned PDF**, or when you need text that is **locked inside an image**. Plain `.jpg`/`.png` files come straight here — markitdown only reads their EXIF metadata.

One SDK (`mistralai`), one client. The CLI lives at `references/mistral_cli.py`. Run it with `uv`.

> Throughout, `<skill>` is the absolute path to this skill folder, the one that contains this `SKILL.md`. Put the real path in when you run a command. Commands work from any directory, so relative paths resolve against where you are.

---

## One-time setup

```bash
cp -n <skill>/references/.env.example <skill>/references/.env   # then paste your MISTRAL_API_KEY
```

Needs [uv](https://docs.astral.sh/uv/). It installs the Python dependencies on the first run.

Get a key from the Mistral console: https://console.mistral.ai/api-keys

The key is read from `references/.env` (git-ignored) or from the `MISTRAL_API_KEY` environment variable. **Never commit the key** — only `.env.example` is tracked.

If a key is already set, skip straight to the capability section.

---

## OCR — read a document / image

```bash
uv run --project <skill>/references <skill>/references/mistral_cli.py ocr <path-or-url> [--out <file.md>] [--pages 0-4] [--text-only] [--json]
```

- `source` (positional) is either a **local path** (image or PDF/DOCX/PPTX) or an **http(s) URL**. Images are sent as `image_url`, documents as `document_url`; local files are sent to Mistral base64-encoded in the request, so do not use this on documents that must stay on the machine.
- **Figures are extracted by default.** Embedded images/figures are saved into a sibling `<out>-images/` folder and their Markdown links are rewired to point there.
- `--text-only` skips figures. Combined with **no `--out`**, it prints the Markdown straight to **stdout** — capture it.
- `--out <file.md>` sets the Markdown path (default `./<source>.md`, auto-suffixed `-1`, `-2`… if it exists). The images folder is derived from it.
- `--pages` limits which **0-indexed** pages are processed, e.g. `--pages 0-4` or `--pages 0,2,5`.
- `--json` dumps the **raw** OCR response (pages, per-image bounding boxes, `usage_info`) as JSON instead of Markdown — use when you need structure, not prose.
- `--upload` sends local files through Mistral's Files API (signed URL) instead of base64 — prefer it for **very large PDFs**.
- Override the model with `--model` (default `mistral-ocr-latest`).

Examples:

```bash
# scanned PDF -> markdown file + extracted figures, printed path
uv run --project <skill>/references <skill>/references/mistral_cli.py ocr ~/scans/contract.pdf --out /tmp/contract.md

# a screenshot/photo, text only, straight to stdout
uv run --project <skill>/references <skill>/references/mistral_cli.py ocr ~/shots/receipt.jpg --text-only

# a remote PDF, just the first two pages
uv run --project <skill>/references <skill>/references/mistral_cli.py ocr https://arxiv.org/pdf/2201.04234 --pages 0-1 --text-only

# raw structured JSON (bounding boxes, usage)
uv run --project <skill>/references <skill>/references/mistral_cli.py ocr ~/scans/form.png --json
```

---

## Output

- **Default (figures on):** writes a `.md` at `--out` (or `./<source>.md`) and, when the document has embedded figures, a sibling `<out>-images/` folder holding each figure (named `p<page>-<id>` so ids don't collide across pages), with the Markdown image links rewired to point at them. Prints a one-line summary: the `.md` path, page count, images saved.
- **`--text-only` with no `--out`:** prints the Markdown to **stdout** and writes nothing.
- **Multi-page docs:** each page is prefixed with a `<!-- page N -->` marker so page boundaries stay visible.
- **`--json`:** the full `resp.model_dump()` to stdout; nothing is written to disk.

---

## Rules

- **Key stays secret.** It lives only in git-ignored `references/.env` (or the `MISTRAL_API_KEY` env var). Never echo it, never write it into `SKILL.md` or a tracked file.
- **Model names drift.** The default is the constant `OCR_MODEL` at the top of `mistral_cli.py`. If a model returns `404 NOT_FOUND`, pass a current name with `--model` (or update the constant).
- **Surface errors.** The CLI prints Mistral's error verbatim to stderr and exits non-zero — relay what it says rather than guessing.
