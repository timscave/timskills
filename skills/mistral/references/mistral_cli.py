#!/usr/bin/env python3
"""Mistral CLI: OCR images and scanned PDFs to Markdown.

Subcommands:

  ocr   run Mistral's Document AI (OCR) on a local image / scanned PDF or a URL
        and get back clean Markdown (text, tables, headings) plus any embedded
        figures saved alongside.

One SDK (`mistralai`), one client. Named `mistral` so more
subcommands (chat, embeddings) can be added later; today it does OCR.

The Mistral API key is read from the environment (MISTRAL_API_KEY), falling back
to a `.env` file next to this script.

Model names drift between releases. They live as the editable constant below and
are overridable per-call with `--model`; if a name 404s, update the constant or
pass `--model`.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

# --- Editable model defaults -------------------------------------------------
# If a model name starts returning 404 / NOT_FOUND, update it here or pass
# --model on the command line.
OCR_MODEL = "mistral-ocr-latest"

# Extensions we treat as images (-> image_url); everything else is sent as a
# document (-> document_url): pdf, docx, pptx, etc.
IMAGE_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".bmp", ".tif", ".tiff",
}

SCRIPT_DIR = Path(__file__).resolve().parent


def _eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def _load_dotenv() -> None:
    """Best-effort load of a sibling `.env` so the key need not be exported."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(SCRIPT_DIR / ".env")


def _get_client():
    """Build a Mistral client, with a clean error when the key is missing."""
    _load_dotenv()
    api_key = os.environ.get("MISTRAL_API_KEY")
    if not api_key:
        _eprint(
            "Error: no Mistral API key found.\n"
            "Set MISTRAL_API_KEY in your environment, or copy "
            f"{SCRIPT_DIR / '.env.example'} -> {SCRIPT_DIR / '.env'} and fill it in."
        )
        sys.exit(2)
    try:
        try:
            from mistralai import Mistral          # SDK 1.x
        except ImportError:
            from mistralai.client import Mistral    # SDK 2.x (namespace-packaged)
    except ImportError:
        _eprint(
            "Error: the mistralai SDK is not installed.\n"
            "Run:  cd "
            f"{SCRIPT_DIR}  && uv sync"
        )
        sys.exit(2)
    return Mistral(api_key=api_key)


def _is_url(source: str) -> bool:
    return source.startswith(("http://", "https://"))


def _is_image_name(name: str) -> bool:
    return Path(name).suffix.lower() in IMAGE_EXTS


def _mime_for(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    return mime or "application/octet-stream"


def _unique_path(path: Path) -> Path:
    """Return `path`, or `path` with a numeric suffix if it already exists."""
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    i = 1
    while True:
        candidate = path.with_name(f"{stem}-{i}{suffix}")
        if not candidate.exists():
            return candidate
        i += 1


def _parse_pages(spec: str | None) -> list[int] | None:
    """Parse `--pages` ('0-4' or '0,2,5' or a mix) into a 0-indexed page list."""
    if not spec:
        return None
    out: list[int] = []
    for tok in spec.split(","):
        tok = tok.strip()
        if not tok:
            continue
        if "-" in tok:
            a, b = tok.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(tok))
    return sorted(set(out)) or None


def _build_document(source: str, upload: bool, client) -> dict:
    """Build the OCR `document` object for a URL or local path.

    Images -> image_url; PDFs / other docs -> document_url. Local files are sent
    as base64 data URLs by default, or uploaded via the Files API when --upload.
    """
    if _is_url(source):
        if _is_image_name(urlparse(source).path):
            return {"type": "image_url", "image_url": source}
        return {"type": "document_url", "document_url": source}

    p = Path(source)
    if not p.is_file():
        _eprint(f"Error: file not found: {p}")
        sys.exit(2)

    is_image = _is_image_name(p.name)

    if upload:
        uploaded = client.files.upload(
            file={"file_name": p.name, "content": p.read_bytes()},
            purpose="ocr",
        )
        signed = client.files.get_signed_url(file_id=uploaded.id)
        if is_image:
            return {"type": "image_url", "image_url": signed.url}
        return {"type": "document_url", "document_url": signed.url}

    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    data_url = f"data:{_mime_for(p)};base64,{b64}"
    if is_image:
        return {"type": "image_url", "image_url": data_url}
    return {"type": "document_url", "document_url": data_url}


def _source_stem(source: str) -> str:
    if _is_url(source):
        return Path(urlparse(source).path).stem or "mistral-ocr"
    return Path(source).stem or "mistral-ocr"


# --- ocr ---------------------------------------------------------------------
def cmd_ocr(args: argparse.Namespace) -> int:
    try:
        pages_arg = _parse_pages(args.pages)
    except ValueError:
        _eprint(f"Error: could not parse --pages {args.pages!r} (use e.g. 0-4 or 0,2,5).")
        return 2

    # Figures are extracted by default; --text-only disables, --include-images
    # forces them on (wins if both are given).
    include = args.include_images or not args.text_only

    client = _get_client()
    document = _build_document(args.source, args.upload, client)

    try:
        resp = client.ocr.process(
            model=args.model,
            document=document,
            include_image_base64=include,
            pages=pages_arg,
        )
    except Exception as exc:  # surface the Mistral error verbatim
        _eprint(f"Mistral error: {exc}")
        return 1

    if args.json:
        print(json.dumps(resp.model_dump(), indent=2, default=str))
        return 0

    pages = list(getattr(resp, "pages", None) or [])
    if not pages:
        _eprint("Warning: Mistral returned no pages.")
        return 1

    # No figures to save and no explicit --out => stream Markdown to stdout so a
    # caller can capture it (like gemini `see`). Otherwise we write files.
    to_stdout = (not include) and not args.out

    out_path = images_dir = None
    if not to_stdout:
        target = Path(args.out) if args.out else Path(f"{_source_stem(args.source)}.md")
        out_path = _unique_path(target)
        images_dir = out_path.with_name(f"{out_path.stem}-images")

    multi = len(pages) > 1
    saved_images = 0
    blocks: list[str] = []
    for page in pages:
        md = getattr(page, "markdown", "") or ""
        if include:
            for img in getattr(page, "images", None) or []:
                b64 = getattr(img, "image_base64", None)
                if not b64:
                    continue
                raw = b64.split(",", 1)[1] if b64.startswith("data:") else b64
                new_name = f"p{page.index}-{img.id}"
                images_dir.mkdir(parents=True, exist_ok=True)
                (images_dir / new_name).write_bytes(base64.b64decode(raw))
                rel = f"{images_dir.name}/{new_name}"
                md = md.replace(f"]({img.id})", f"]({rel})")
                saved_images += 1
        if multi:
            md = f"<!-- page {page.index} -->\n\n{md}"
        blocks.append(md)

    joined = "\n\n".join(blocks)

    if to_stdout:
        print(joined)
        return 0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(joined, encoding="utf-8")
    summary = f"Wrote {out_path}  ({len(pages)} page{'s' if multi else ''}"
    if saved_images:
        summary += f", {saved_images} image{'s' if saved_images != 1 else ''} -> {images_dir}"
    summary += ")"
    print(summary)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mistral_cli.py",
        description="OCR images and documents to Markdown with Mistral.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_ocr = sub.add_parser("ocr", help="OCR a local image / scanned PDF or a URL")
    p_ocr.add_argument("source", help="path to a local image/PDF, or an http(s) URL")
    p_ocr.add_argument(
        "--out",
        help="output Markdown path (default: ./<source>.md; figures go in <out>-images/)",
    )
    p_ocr.add_argument(
        "--pages",
        help="0-indexed pages to OCR, e.g. 0-4 or 0,2,5 (default: all)",
    )
    p_ocr.add_argument(
        "--text-only",
        action="store_true",
        help="skip embedded figures; with no --out, print Markdown to stdout",
    )
    p_ocr.add_argument(
        "--include-images",
        action="store_true",
        help="extract embedded figures (this is the default; wins over --text-only)",
    )
    p_ocr.add_argument(
        "--upload",
        action="store_true",
        help="upload local files via the Files API instead of base64 (better for big PDFs)",
    )
    p_ocr.add_argument(
        "--json",
        action="store_true",
        help="print the raw OCR response as JSON instead of Markdown",
    )
    p_ocr.add_argument("--model", default=OCR_MODEL, help=f"default: {OCR_MODEL}")
    p_ocr.set_defaults(func=cmd_ocr)

    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
