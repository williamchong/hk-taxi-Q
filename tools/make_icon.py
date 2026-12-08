"""Compose the app icon: the drifting taxi over a night-asphalt field.

**Two layers, as Apple's layered icons want them.** The foreground is
`game/assets/authored/icon/taxi_layer.png`, the taxi's tail mid-drift on a
transparent background, rendered from the game's own model by
`scenes/dev/icon_render.tscn`:

    godot --path game --resolution 1024x1024 --windowed \\
        res://scenes/dev/icon_render.tscn -- --menu=off

The background is drawn here: a radial gradient, nothing else. This tool lays
the one on the other with a soft drop shadow and writes every icon the exports
read, so a re-render of the layer is one re-run here, and `test_make_icon.py`
fails when a committed icon is stale.

- `icon.png`: 1024 px, opaque. `config/icon`, which the iOS, macOS and web
  exports scale every size from.
- `android_foreground.png` / `android_background.png`: 432 px adaptive-icon
  layers. The launcher crops the canvas to any mask inside a 264 px circle, so
  the taxi is scaled into that. No themed (monochrome) layer: the taxi's
  silhouette reads as a blob, and a launcher without one shows the full icon.

The icon is hand-authored (CC BY-SA, `assets/authored/LICENSE`): the game's own
taxi and shapes, no frame of the city, which would be the government data
committed in another form (hard rule 7).
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "game/assets/authored/icon"
TAXI_LAYER = ICON_DIR / "taxi_layer.png"

## The App Store's size; every other iOS size is scaled from it.
SIDE_PX = 1024
## Android's adaptive canvas (108 dp at xxxhdpi) and its safe circle (66 dp).
ANDROID_PX = 432
ANDROID_SAFE_PX = 264

## The field: lit road at the centre, falling to night at the corners.
FIELD_INNER = (70, 76, 88)
FIELD_OUTER = (16, 17, 22)
## Where the light sits, as a fraction of the side, and how fast it falls off.
FIELD_CENTRE = (0.5, 0.42)
FIELD_FALLOFF = 1.25

## iOS's corner radius, as a fraction of the side: what it rounds away.
IOS_CORNER = 0.225
## The taxi's longer side, as a fraction of the icon's: clear of iOS's corners.
TAXI_FRACTION = 700 / SIDE_PX
## The taxi sits this far below centre, as a fraction of the side.
TAXI_DROP = 10 / SIDE_PX
## Drop shadow: offset and blur as fractions of the side, and its opacity.
SHADOW_OFFSET = (10 / SIDE_PX, 34 / SIDE_PX)
SHADOW_BLUR = 26 / SIDE_PX
SHADOW_OPACITY = 0.55

log = logging.getLogger(__name__)


def field(side: int) -> Image.Image:
    """The background layer: a radial gradient from the lit centre to the corners."""
    # `radial_gradient` is 0 at its centre and 255 at its rim, on a 256 px square.
    ramp = Image.radial_gradient("L").resize((side * 2, side * 2))
    left = round(side - FIELD_CENTRE[0] * side)
    top = round(side - FIELD_CENTRE[1] * side)
    mask = ramp.crop((left, top, left + side, top + side))
    mask = mask.point(lambda v: min(255, int(v * FIELD_FALLOFF)))
    return Image.composite(
        Image.new("RGB", (side, side), FIELD_OUTER),
        Image.new("RGB", (side, side), FIELD_INNER),
        mask,
    )


def cropped(taxi: Image.Image) -> Image.Image:
    """The taxi layer cut to its drawn pixels."""
    taxi = taxi.convert("RGBA")
    return taxi.crop(taxi.getchannel("A").getbbox())


def foreground(taxi: Image.Image, side: int, longest_px: int) -> Image.Image:
    """The taxi cropped to itself, scaled, centred and shadowed, on transparency."""
    taxi = cropped(taxi)
    scale = longest_px / max(taxi.size)
    taxi = taxi.resize((round(taxi.width * scale), round(taxi.height * scale)), Image.LANCZOS)
    x = (side - taxi.width) // 2
    y = (side - taxi.height) // 2 + round(TAXI_DROP * side)
    shadow_alpha = Image.new("L", (side, side), 0)
    shadow_alpha.paste(
        taxi.getchannel("A"),
        (x + round(SHADOW_OFFSET[0] * side), y + round(SHADOW_OFFSET[1] * side)),
    )
    shadow_alpha = shadow_alpha.filter(ImageFilter.GaussianBlur(SHADOW_BLUR * side))
    layer = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    layer.putalpha(shadow_alpha.point(lambda v: int(v * SHADOW_OPACITY)))
    layer.alpha_composite(taxi, (x, y))
    return layer


def icon(taxi: Image.Image) -> Image.Image:
    """The flattened 1024 px icon."""
    out = field(SIDE_PX).convert("RGBA")
    out.alpha_composite(foreground(taxi, SIDE_PX, round(TAXI_FRACTION * SIDE_PX)))
    return out.convert("RGB")


def circle_fit(taxi: Image.Image, side: int, radius_px: float) -> int:
    """The longest side that keeps the taxi's solid pixels within `radius_px` of
    the canvas centre once `foreground` has placed it (the drop included).
    Measured from the crop's centre, which is where `foreground` centres it."""
    taxi = cropped(taxi)
    alpha = taxi.getchannel("A")
    cx, cy = taxi.width / 2, taxi.height / 2
    drop = TAXI_DROP * side
    # Reach in units of the longest side, so the drop can be added after scaling.
    longest = max(taxi.size)
    reach = 0.0
    for y in range(0, taxi.height, 2):
        for x in range(0, taxi.width, 2):
            if alpha.getpixel((x, y)) > 200:
                reach = max(reach, ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 / longest)
    # A solid pixel at fraction `reach` sits at most `reach * L + drop` out.
    return int((radius_px - drop) / reach)


def android_layers(taxi: Image.Image) -> dict[str, Image.Image]:
    """Android's adaptive foreground and background layers."""
    longest = circle_fit(taxi, ANDROID_PX, ANDROID_SAFE_PX / 2)
    return {
        "android_foreground.png": foreground(taxi, ANDROID_PX, longest),
        "android_background.png": field(ANDROID_PX),
    }


def write_icons(out_dir: Path, taxi_layer: Path = TAXI_LAYER) -> list[Path]:
    """Write every icon into `out_dir` and return their paths."""
    taxi = Image.open(taxi_layer)
    images = {"icon.png": icon(taxi), **android_layers(taxi)}
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, image in images.items():
        path = out_dir / name
        image.save(path, optimize=True)
        written.append(path)
    return written


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=ICON_DIR, help="output directory")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for path in write_icons(args.out_dir):
        log.info("%s: %d B", path, path.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
