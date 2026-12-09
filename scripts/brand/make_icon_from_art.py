"""Overlytix app icons, cut from the owner's logo artwork (logo-full.webp).

The artwork is the full logo: the mark (blue ring, orange arrow, cricket ball,
rising bars) above the OVERLYTIX wordmark, on a floodlit-stadium background.
App icons need the mark alone, so this script crops a square around the mark,
fades out the top of the wordmark that falls inside the crop, and writes every
icon size the app uses. It also writes logo-splash.webp, the full logo at the
size the loading screen shows it. Run from the repo root:

    python scripts/brand/make_icon_from_art.py
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ART = os.path.join(ROOT, "logo-full.webp")

# Mark position in the 1254px artwork (measured): centre and square side.
CX, CY, SIDE = 665, 507, 824
WORDMARK_TOP = 852          # first row of the wordmark, in artwork pixels
BG = (1, 12, 44)            # artwork's own dark navy, used for fades and padding
SPLASH = 640                # loading-screen logo, shown at up to 320 CSS px


def mark_square(art):
    """Square crop centred on the mark, with the wordmark strip faded to navy."""
    s = art.size[0] / 1254.0
    half = SIDE * s / 2
    box = tuple(int(round(v)) for v in (CX * s - half, CY * s - half, CX * s + half, CY * s + half))
    crop = art.crop(box).convert("RGB")
    w, h = crop.size
    a = np.asarray(crop).astype(float)
    start = (WORDMARK_TOP - 34) * s - box[1]      # fade begins just above the wordmark
    end = (WORDMARK_TOP - 4) * s - box[1]
    y = np.arange(h)[:, None, None]
    t = np.clip((y - start) / max(end - start, 1), 0, 1)
    t = t * t * (3 - 2 * t)                        # smoothstep
    a = a * (1 - t) + np.array(BG, float) * t
    return Image.fromarray(a.astype(np.uint8), "RGB")


def padded(mark, size, scale):
    """Mark shrunk toward the centre on navy, edges feathered (maskable safe zone)."""
    canvas = Image.new("RGB", (size, size), BG)
    n = int(size * scale)
    m = mark.resize((n, n), Image.LANCZOS)
    mask = Image.new("L", (n, n), 0)
    pad = int(n * 0.07)
    ImageDraw.Draw(mask).rectangle((pad, pad, n - pad, n - pad), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(pad * 0.6))
    canvas.paste(m, ((size - n) // 2, (size - n) // 2), mask)
    return canvas


def main():
    art = Image.open(ART).convert("RGB")
    mark = mark_square(art)
    out = {
        "logo.png": mark.resize((512, 512), Image.LANCZOS),
        "logo-192.png": mark.resize((192, 192), Image.LANCZOS),
        "apple-touch-icon.png": mark.resize((180, 180), Image.LANCZOS),
        "favicon-32.png": mark.resize((32, 32), Image.LANCZOS),
        "logo-maskable.png": padded(mark, 512, 0.80),
    }
    for name, im in out.items():
        im.save(os.path.join(ROOT, name), "PNG", optimize=True)
        print(name, im.size)
    # Loading screen: the whole logo (mark and wordmark), small enough to arrive first on a slow connection.
    splash = art.resize((SPLASH, SPLASH), Image.LANCZOS)
    splash.save(os.path.join(ROOT, "logo-splash.webp"), "WEBP", quality=80, method=6)
    print("logo-splash.webp", splash.size)
    # Header and footer logo: the mark at the size it is drawn, so the header never waits on a large file.
    nav = out["logo.png"].resize((96, 96), Image.LANCZOS)
    nav.save(os.path.join(ROOT, "logo-nav.webp"), "WEBP", quality=86, method=6)
    print("logo-nav.webp", nav.size)


if __name__ == "__main__":
    main()
