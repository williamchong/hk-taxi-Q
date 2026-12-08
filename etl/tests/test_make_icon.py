"""The app icon compositor (`tools/make_icon.py`).

**The committed-asset guard.** The icons are build output that is committed,
and `tools/check.sh` does not know this tool exists. Regenerating and comparing
pixels is what catches "re-rendered the taxi layer, forgot to re-run".
"""

from __future__ import annotations

from pathlib import Path

from make_icon import (
    ANDROID_PX,
    ANDROID_SAFE_PX,
    ICON_DIR,
    IOS_CORNER,
    SIDE_PX,
    field,
    write_icons,
)
from PIL import Image, ImageChops, ImageDraw


def test_the_committed_icons_match_the_compositor(tmp_path: Path) -> None:
    for fresh in write_icons(tmp_path):
        shipped_path = ICON_DIR / fresh.name
        assert shipped_path.exists(), f"{fresh.name} is not committed"
        # Pixels, not bytes: the PNG's deflate stream may differ by zlib build.
        shipped = Image.open(shipped_path).convert("RGBA")
        drawn = Image.open(fresh).convert("RGBA")
        assert shipped.size == drawn.size
        assert ImageChops.difference(shipped, drawn).getbbox() is None, (
            f"{fresh.name} is stale — re-run tools/make_icon.py"
        )


def test_the_store_icon_is_opaque_and_full_size() -> None:
    # App Store Connect refuses an icon with an alpha channel.
    image = Image.open(ICON_DIR / "icon.png")
    assert image.mode == "RGB"
    assert image.size == (SIDE_PX, SIDE_PX)


def test_the_corners_are_bare_field() -> None:
    # The taxi and its shadow stay off the corners iOS rounds away.
    image = Image.open(ICON_DIR / "icon.png").convert("RGB")
    drawn = ImageChops.difference(image, field(SIDE_PX)).convert("L")
    # Everything outside a rounded square of iOS's corner radius.
    outside = Image.new("L", image.size, 255)
    ImageDraw.Draw(outside).rounded_rectangle(
        [0, 0, SIDE_PX - 1, SIDE_PX - 1], radius=round(IOS_CORNER * SIDE_PX), fill=0
    )
    assert ImageChops.multiply(drawn, outside).getbbox() is None


def test_the_android_taxi_stays_inside_the_safe_circle() -> None:
    front = Image.open(ICON_DIR / "android_foreground.png")
    assert front.size == (ANDROID_PX, ANDROID_PX)
    centre = ANDROID_PX / 2
    radius = ANDROID_SAFE_PX / 2
    alpha = front.getchannel("A")
    # The taxi itself, not the faint tail of its shadow.
    solid = [
        (x, y)
        for y in range(0, ANDROID_PX, 2)
        for x in range(0, ANDROID_PX, 2)
        if alpha.getpixel((x, y)) > 200
    ]
    assert solid
    far = max(((x - centre) ** 2 + (y - centre) ** 2) ** 0.5 for x, y in solid)
    # Two pixels: `circle_fit` samples every other pixel and truncates.
    assert far <= radius + 2
