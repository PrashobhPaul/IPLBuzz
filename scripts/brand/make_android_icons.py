#!/usr/bin/env python3
"""Android launcher icon and launch-screen logo, cut from the app icon (logo.png).

Android masks launcher icons to a circle, squircle or rounded square and may zoom them, so the mark
has to sit inside the middle 61% of a 108dp canvas. logo.png is the mark on its own artwork
background; here it is scaled into that safe zone and its edges are feathered into the flat navy
(the same navy the adaptive icon uses as its background), so no square outline shows.

Run from the repo root after logo.png changes (scripts/brand/make_icon_from_art.py writes it):

    python scripts/brand/make_android_icons.py
"""
import os
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RES = os.path.join(ROOT, "android", "app", "src", "main", "res")
ASSETS = os.path.join(ROOT, "android", "app", "src", "main", "assets")
NAVY = (1, 12, 44)


def feathered(logo, size, edge=0.09):
    """The logo at `size` px with its outer `edge` fraction fading to transparent."""
    im = logo.resize((size, size), Image.LANCZOS).convert("RGBA")
    pad = int(size * edge)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, size - pad, size - pad], radius=pad * 2, fill=255)
    im.putalpha(mask.filter(ImageFilter.GaussianBlur(pad / 2)))
    return im


def on_navy(logo, canvas, share):
    out = Image.new("RGB", (canvas, canvas), NAVY)
    mark = feathered(logo, int(canvas * share))
    off = (canvas - mark.size[0]) // 2
    out.paste(mark, (off, off), mark)
    return out


def main():
    logo = Image.open(os.path.join(ROOT, "logo.png")).convert("RGB")
    jobs = {
        os.path.join(RES, "mipmap-xxxhdpi", "ic_launcher_foreground.png"): on_navy(logo, 432, 0.60),   # 108dp at 4x
        os.path.join(RES, "drawable-nodpi", "launch_logo.png"): on_navy(logo, 600, 1.0),               # shown at 200dp
        os.path.join(ASSETS, "logo.png"): on_navy(logo, 256, 1.0),                                    # offline page
    }
    for path, im in jobs.items():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        im.save(path, "PNG", optimize=True)
        print(os.path.relpath(path, ROOT), im.size)


if __name__ == "__main__":
    main()
