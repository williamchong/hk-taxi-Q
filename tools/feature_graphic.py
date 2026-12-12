"""Set Google Play's feature graphic from one of the game's own frames.

The frame fills the 1024x500 banner, dimmed under the game's title in the
menu's brush (`Q218`) over a stroke of the brush in the taxi's red, as
`tools/caption_screenshot.py` sets a screenshot's head. The title is the menu's
own (`menu_text.json`), so the committed subsets carry it.

Run by `tools/store_screenshots.sh`:

    python tools/feature_graphic.py <frame.png> <out.png> --lang en
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from caption_screenshot import HEAD_FACE, draw_head, fitted, lacking
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parent.parent
MENU_TEXT = ROOT / "game" / "tuning" / "menu_text.json"

SIZE = (1024, 500)
# Shares of the banner's height: the title's size and its line.
HEAD = 0.20
HEAD_Y = 0.50
# How much of the frame's light is kept.
DIM = 0.62


def title_of(lang: str) -> str:
    """The menu's title, refused if the brush lacks a character."""
    title = json.loads(MENU_TEXT.read_text(encoding="utf-8"))["strings"]["title"][lang]
    missing = lacking(HEAD_FACE[lang], title)
    if missing:
        raise SystemExit(f"{HEAD_FACE[lang]} lacks {missing}, asked for by the title ({lang})")
    return title


def compose(frame: Image.Image, title: str, lang: str) -> Image.Image:
    """The frame at `SIZE`, dimmed, under the title."""
    width, height = SIZE
    back = ImageOps.fit(frame.convert("RGB"), SIZE, Image.LANCZOS)
    canvas = Image.blend(Image.new("RGB", SIZE, (0, 0, 0)), back, DIM)
    font = fitted(HEAD_FACE[lang], title, height * HEAD, width * 0.80)
    draw_head(ImageDraw.Draw(canvas), width / 2, height * HEAD_Y, title, font, font.size)
    return canvas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("frame", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--lang", required=True, choices=sorted(HEAD_FACE))
    args = parser.parse_args(argv)
    compose(Image.open(args.frame), title_of(args.lang), args.lang).save(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
