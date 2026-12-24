#!/usr/bin/env python3
"""Gemini CLI: read images (see) and generate them (draw).

Subcommands:

  see     pass one or more local images (+ optional context prompt) to Gemini
          and print back a text description / extracted information.

  draw    send a text prompt (+ optional reference images) to Gemini's image
          model and save the generated image.

  models  list the models your API key can actually use, annotated by capability
          (DRAW = image generation, SEE/text otherwise), so you never have to
          remember model names.

One SDK (`google-genai`), one client. The only thing that differs between the
two paths is the model string and whether we read text or image parts back.

The Gemini API key is read from the environment (GEMINI_API_KEY, then
GOOGLE_API_KEY), falling back to a `.env` file next to this script.

Model names drift between Gemini releases. They live as the editable constants
below and are overridable per-call with `--model`; if a name 404s, update the
constant or pass `--model`.
"""

from __future__ import annotations

import argparse
import mimetypes
import os
import sys
from pathlib import Path

# --- Editable model defaults -------------------------------------------------
# If a model name starts returning 404 / NOT_FOUND, update it here or pass
# --model on the command line.
SEE_MODEL = "gemini-3.5-flash-lite"     # cheap/fast vision; 3.8-flash is smarter
DRAW_MODEL = "gemini-3.1-flash-image"   # "Nano Banana" flash; *-pro-image for quality

# Gemini's reference-image cap for the image models (object + character refs).
MAX_REF_IMAGES = 14

# Aspect ratios the Gemini image models accept via image_config.aspect_ratio.
# Omit --aspect to let the model decide (and convey ratio via prompt wording).
SUPPORTED_ASPECT_RATIOS = (
    "1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9",
)

# Canonical file extension per image MIME type Gemini returns, so a drawn file
# is saved with an extension that matches its actual bytes (the image models
# hand back JPEG for photographic / baked-text renders, not PNG).
_MIME_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}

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
    """Build a genai client, with a clean error when the key is missing."""
    _load_dotenv()
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        _eprint(
            "Error: no Gemini API key found.\n"
            "Set GEMINI_API_KEY in your environment, or copy "
            f"{SCRIPT_DIR / '.env.example'} -> {SCRIPT_DIR / '.env'} and fill it in."
        )
        sys.exit(2)
    try:
        from google import genai
    except ImportError:
        _eprint(
            "Error: the google-genai SDK is not installed.\n"
            "Run:  cd "
            f"{SCRIPT_DIR}  && uv sync"
        )
        sys.exit(2)
    return genai.Client(api_key=api_key)


def _mime_for(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    if mime and mime.startswith("image/"):
        return mime
    # Fall back to a sane default for unrecognized extensions.
    return "image/png"


def _read_image_part(path: Path):
    from google.genai import types

    data = path.read_bytes()
    return types.Part.from_bytes(data=data, mime_type=_mime_for(path))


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


# --- see ---------------------------------------------------------------------
def cmd_see(args: argparse.Namespace) -> int:
    images: list[Path] = []
    for raw in args.images:
        p = Path(raw)
        if not p.is_file():
            _eprint(f"Error: image not found: {p}")
            return 2
        images.append(p)

    client = _get_client()
    contents = [_read_image_part(p) for p in images]
    contents.append(args.prompt)

    try:
        response = client.models.generate_content(model=args.model, contents=contents)
    except Exception as exc:  # surface the Gemini error verbatim
        _eprint(f"Gemini error: {exc}")
        return 1

    text = getattr(response, "text", None)
    if not text:
        _eprint("Warning: Gemini returned no text.")
        return 1
    print(text)
    return 0


# --- draw --------------------------------------------------------------------
def cmd_draw(args: argparse.Namespace) -> int:
    refs: list[Path] = []
    for raw in args.ref or []:
        p = Path(raw)
        if not p.is_file():
            _eprint(f"Error: reference image not found: {p}")
            return 2
        refs.append(p)

    if len(refs) > MAX_REF_IMAGES:
        _eprint(
            f"Error: {len(refs)} reference images given; the model accepts at most "
            f"{MAX_REF_IMAGES}."
        )
        return 2

    client = _get_client()
    contents: list[object] = [args.prompt]
    contents.extend(_read_image_part(p) for p in refs)

    # Aspect ratio is opt-in: only build a config when --aspect is given, so the
    # default call is unchanged for models that don't support image_config.
    config = None
    if args.aspect:
        from google.genai import types

        config = types.GenerateContentConfig(
            image_config=types.ImageConfig(aspect_ratio=args.aspect),
        )

    try:
        response = client.models.generate_content(
            model=args.model, contents=contents, config=config
        )
    except Exception as exc:
        _eprint(f"Gemini error: {exc}")
        return 1

    requested = Path(args.out)
    out = requested
    saved = False
    for part in getattr(response, "parts", None) or []:
        inline = getattr(part, "inline_data", None)
        if inline is not None:
            # Save with the extension that matches the bytes Gemini actually
            # returned, so a file's format and its extension never disagree
            # (the image models return JPEG for photographic / baked-text
            # renders even when the caller asked for a .png path).
            mime = getattr(inline, "mime_type", None) or "image/png"
            ext = _MIME_EXT.get(mime) or mimetypes.guess_extension(mime) or requested.suffix or ".png"
            out = _unique_path(requested.with_suffix(ext))
            data = getattr(inline, "data", None)
            if data is not None:
                out.write_bytes(data)        # raw bytes — preserve the original encoding
            else:
                part.as_image().save(out)
            saved = True
            break
        text = getattr(part, "text", None)
        if text:
            _eprint(f"Gemini: {text}")

    if not saved:
        _eprint("Error: Gemini returned no image. It may have refused the prompt.")
        return 1

    print(str(out))
    return 0


# --- models ------------------------------------------------------------------
def cmd_models(args: argparse.Namespace) -> int:
    client = _get_client()
    try:
        models = list(client.models.list())
    except Exception as exc:
        _eprint(f"Gemini error: {exc}")
        return 1

    rows = []
    for m in models:
        name = (getattr(m, "name", "") or "").removeprefix("models/")
        if not name:
            continue
        actions = getattr(m, "supported_actions", None) or []
        # Classify: image-gen models have "image" or "banana" in the name, or advertise an
        # image-generation action; everything else is a text/vision model.
        is_draw = any(k in name.lower() for k in ("image", "banana")) or any(
            "image" in str(a).lower() and "gen" in str(a).lower() for a in actions
        )
        is_gen = any("generatecontent" in str(a).lower() for a in actions) or not actions
        if args.filter == "draw" and not is_draw:
            continue
        if args.filter == "see" and (is_draw or not is_gen):
            continue
        if not args.all and not name.startswith("gemini-"):
            continue
        cap = "DRAW" if is_draw else ("SEE " if is_gen else "    ")
        display = getattr(m, "display_name", "") or ""
        rows.append((cap, name, display))

    if not rows:
        _eprint("No models matched. Try `models --all`.")
        return 1

    rows.sort(key=lambda r: (r[0] != "DRAW", r[1]))  # DRAW first, then alpha
    width = max(len(r[1]) for r in rows)
    print(f"{'CAP':4}  {'MODEL':{width}}  DISPLAY NAME")
    for cap, name, display in rows:
        print(f"{cap:4}  {name:{width}}  {display}")
    print(
        "\nUse with: see --model <MODEL>  |  draw --model <MODEL>\n"
        "DRAW = image generation; SEE = text/vision (all SEE models accept images)."
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gemini_cli.py",
        description="Read images (see) and generate them (draw) with Gemini.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_see = sub.add_parser("see", help="describe / extract info from image(s)")
    p_see.add_argument("images", nargs="+", help="path(s) to local image file(s)")
    p_see.add_argument(
        "--prompt",
        default="Describe this image in detail.",
        help="context / question to ask about the image(s)",
    )
    p_see.add_argument("--model", default=SEE_MODEL, help=f"default: {SEE_MODEL}")
    p_see.set_defaults(func=cmd_see)

    p_draw = sub.add_parser("draw", help="generate an image from a prompt")
    p_draw.add_argument("prompt", help="text description of the image to generate")
    p_draw.add_argument(
        "--ref",
        action="append",
        help="reference image path (repeatable, up to %d)" % MAX_REF_IMAGES,
    )
    p_draw.add_argument(
        "--out", default="gemini-output.png", help="output image path (default: ./gemini-output.png); the extension follows the returned format"
    )
    p_draw.add_argument(
        "--aspect",
        choices=SUPPORTED_ASPECT_RATIOS,
        metavar="RATIO",
        help="image aspect ratio (e.g. 16:9, 1:1, 9:16); omit to let the model decide. "
        "Choices: " + ", ".join(SUPPORTED_ASPECT_RATIOS),
    )
    p_draw.add_argument("--model", default=DRAW_MODEL, help=f"default: {DRAW_MODEL}")
    p_draw.set_defaults(func=cmd_draw)

    p_models = sub.add_parser("models", help="list available models by capability")
    p_models.add_argument(
        "--filter",
        choices=["see", "draw"],
        help="show only SEE (text/vision) or DRAW (image-gen) models",
    )
    p_models.add_argument(
        "--all",
        action="store_true",
        help="include non-gemini models (imagen, embeddings, etc.)",
    )
    p_models.set_defaults(func=cmd_models, filter=None)

    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
