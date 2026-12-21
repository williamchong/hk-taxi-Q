"""Cut the Chinese brush face down to the characters the landing site sets in it.

    <python with fonttools and brotli> tools/site_font.py

The site's headings are in the menu's own brush (`TaxiAceBrush-Medium.ttf`, a
renamed subset of Bakudai, OFL 1.1). The game's copy carries the game's text,
238 kB as WOFF2; the page sets ten headings in it, so this keeps the characters
of those and writes `site/public/fonts/TaxiAceBrush-Site.woff2`, about 19 kB.
A heading that needs a character the game's file lacks is refused: the page
would set that one character in another face.

Run it after changing a `title` or the `name` in `site/i18n/locales/zh-hant.json`.
WOFF2 needs `brotli`, which the repo's environment does not carry, so run it
from any environment holding `fonttools` and `brotli`. Knewave, the English
brush, is the published file re-wrapped as WOFF2 and needs no cut.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "game/assets/authored/fonts/TaxiAceBrush-Medium.ttf"
LOCALE = ROOT / "site/i18n/locales/zh-hant.json"
OUT = ROOT / "site/public/fonts/TaxiAceBrush-Site.woff2"
# The one `title` the page does not set in the brush: the browser tab's.
NOT_BRUSH = ("meta",)
FIRST_CJK = 0x2E80


def brush_text(locale: dict) -> str:
    """The CJK characters of the game's name and the section titles, sorted."""
    titles = [
        section["title"]
        for key, section in locale.items()
        if key not in NOT_BRUSH and isinstance(section, dict) and "title" in section
    ]
    texts = [locale["name"], *titles]
    return "".join(sorted({c for text in texts for c in text if ord(c) >= FIRST_CJK}))


def main() -> int:
    text = brush_text(json.loads(LOCALE.read_text(encoding="utf-8")))
    carried = TTFont(SOURCE).getBestCmap()
    missing = [c for c in text if ord(c) not in carried]
    if missing:
        print(f"{SOURCE.name} has no {''.join(missing)}: reword the heading", file=sys.stderr)
        return 1
    options = subset.Options()
    options.flavor = "woff2"
    options.name_IDs = ["*"]
    font = subset.load_font(str(SOURCE), options)
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=text)
    subsetter.subset(font)
    subset.save_font(font, str(OUT), options)
    print(f"{OUT.relative_to(ROOT)}: {len(text)} characters, {OUT.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
