"""Overlytix background: top-down cricket ground drawn as thin data lines on
navy, with a warm glow from above. Original artwork, drawn in code."""
import math, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
K = 2  # supersample

def bg():
    w, h = W * K, H * K
    y, x = np.mgrid[0:h, 0:w]
    xn, yn = x / w, y / h
    top = np.array([24, 52, 104]); bot = np.array([6, 11, 24])
    t = np.clip(yn ** 0.8, 0, 1)[..., None]
    img = top * (1 - t) + bot * t
    # warm glow from the top centre
    g = np.exp(-(((xn - 0.5) / 0.42) ** 2 + ((yn - 0.02) / 0.26) ** 2))[..., None]
    img = img + np.array([150, 105, 25]) * 0.85 * g  # additive warm glow
    # cool side glows
    for sx in (0.0, 1.0):
        sg = np.exp(-(((xn - sx) / 0.35) ** 2 + ((yn - 0.18) / 0.22) ** 2))[..., None]
        img = img * (1 - 0.25 * sg) + np.array([90, 140, 230]) * 0.25 * sg
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")

def main(out):
    im = bg()
    w, h = im.size
    lines = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(lines)
    cx, cy = w / 2, h * 0.62
    # boundary and 30-yard circle (ellipses seen in perspective)
    for rx, ry, a, wd in [(w * 0.62, h * 0.30, 70, 4), (w * 0.40, h * 0.19, 60, 3), (w * 0.78, h * 0.38, 35, 3)]:
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=a, width=wd * K)
    # pitch strip with creases
    pw, ph = w * 0.028, h * 0.07
    d.rectangle([cx - pw, cy - ph, cx + pw, cy + ph], outline=80, width=3 * K)
    for yy in (cy - ph * 0.78, cy + ph * 0.78):
        d.line([(cx - pw * 1.6, yy), (cx + pw * 1.6, yy)], fill=90, width=3 * K)
    # fielding grid dots
    for gx in range(0, w, 54 * K):
        for gy in range(int(h * 0.30), h, 54 * K):
            d.ellipse([gx - 2 * K, gy - 2 * K, gx + 2 * K, gy + 2 * K], fill=40)
    im.paste((190, 212, 250), mask=lines.point(lambda v: min(255, int(v * 1.5))))

    # gold data traces rising from the pitch: an over's worth of shots
    tr = Image.new("L", im.size, 0)
    t = ImageDraw.Draw(tr)
    rng = np.random.default_rng(6)
    sx, sy = cx, cy + ph * 0.78  # striker's crease
    for i, deg in enumerate([-150, -100, -62, -25, 20, 160]):
        ang = math.radians(deg + rng.uniform(-6, 6))
        L = w * rng.uniform(0.42, 0.6)
        x1, y1 = sx + L * math.cos(ang), sy + L * 0.62 * math.sin(ang)
        mx, my = (sx + x1) / 2, (sy + y1) / 2 - h * 0.05
        pts = [((1 - s) ** 2 * sx + 2 * (1 - s) * s * mx + s ** 2 * x1,
                (1 - s) ** 2 * sy + 2 * (1 - s) * s * my + s ** 2 * y1) for s in np.linspace(0, 1, 60)]
        t.line(pts, fill=170, width=4 * K)
        t.ellipse([x1 - 7 * K, y1 - 7 * K, x1 + 7 * K, y1 + 7 * K], fill=200)
    glow = tr.filter(ImageFilter.GaussianBlur(10 * K))
    im.paste((245, 179, 1), mask=glow)
    im.paste((255, 210, 90), mask=tr)

    im = im.resize((W, H), Image.LANCZOS)
    im.save(out, quality=84, optimize=True, progressive=True)

if __name__ == "__main__":
    main(sys.argv[1])
