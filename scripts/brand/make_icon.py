"""Overlytix app icon: an 'over' of six balls drawn as a broken gold ring,
with a rising data line that breaks out of it (Beyond the Game).
Original artwork, drawn in code."""
import math, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

S = 2048  # supersampled canvas

def radial_bg(size, inner=(26, 58, 112), outer=(7, 13, 26), cx=0.5, cy=0.42, r=0.75):
    y, x = np.mgrid[0:size, 0:size] / size
    d = np.clip(np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r, 0, 1) ** 1.2
    img = np.zeros((size, size, 3))
    for i in range(3):
        img[..., i] = inner[i] * (1 - d) + outer[i] * d
    return Image.fromarray(img.astype(np.uint8), "RGB")

def gold_fill(size):
    # diagonal gold -> amber gradient used as a fill texture
    y, x = np.mgrid[0:size, 0:size] / size
    t = np.clip((x * 0.6 + (1 - y) * 0.4), 0, 1)
    a, b = np.array([255, 205, 60]), np.array([242, 135, 42])
    img = a * t[..., None] + b * (1 - t[..., None])
    return Image.fromarray(img.astype(np.uint8), "RGB")

def draw_mark(scale=1.0, bg=True):
    """scale <1 shrinks the mark toward the centre (for maskable safe zone)."""
    base = radial_bg(S) if bg else Image.new("RGB", (S, S), (7, 13, 26))
    c = S / 2
    cx, cy = c - 50 * scale, c + 30 * scale  # optical centre of the mark
    def P(v):  # scale around centre
        return c + (v - c) * scale

    # subtle field grid
    grid = Image.new("L", (S, S), 0)
    g = ImageDraw.Draw(grid)
    step = S / 16
    for i in range(17):
        g.line([(i * step, 0), (i * step, S)], fill=18, width=3)
        g.line([(0, i * step), (S, i * step)], fill=18, width=3)
    base.paste((120, 150, 210), mask=grid)

    # ring of six ball segments
    R = 600 * scale
    W = 138 * scale
    mask = Image.new("L", (S, S), 0)
    m = ImageDraw.Draw(mask)
    gap = 30  # degrees between balls (round caps eat ~16)
    start0 = -90 + gap / 2 + 60  # leave the top-right segment open for the breakout
    segs = []
    for k in range(6):
        a0 = -90 + k * 60 + gap / 2
        a1 = a0 + 60 - gap
        segs.append((a0, a1))
    box = [cx - R, cy - R, cx + R, cy + R]
    for k, (a0, a1) in enumerate(segs):
        if k == 0:  # this ball is 'in play': drawn separately as the glow node
            continue
        m.arc(box, a0, a1, fill=255, width=int(W))
    # round the segment ends
    for k, (a0, a1) in enumerate(segs):
        if k == 0:
            continue
        for a in (a0, a1):
            rr = R - W / 2
            x, y = cx + rr * math.cos(math.radians(a)), cy + rr * math.sin(math.radians(a))
            m.ellipse([x - W / 2, y - W / 2, x + W / 2, y + W / 2], fill=255)

    # rising data line inside the ring, breaking out through the open segment
    pts = [(-360, 240), (-190, 60), (10, 150), (250, -190), (610, -560)]
    pts = [(cx + px * scale, cy + py * scale) for px, py in pts]
    line = Image.new("L", (S, S), 0)
    l = ImageDraw.Draw(line)
    LW = int(100 * scale)
    l.line(pts, fill=255, width=LW, joint="curve")
    for (x, y) in pts[:-1]:
        l.ellipse([x - LW * 0.62, y - LW * 0.62, x + LW * 0.62, y + LW * 0.62], fill=255)

    # bars behind the line (silver, quiet)
    bars = Image.new("L", (S, S), 0)
    b = ImageDraw.Draw(bars)
    bw = 110 * scale
    for i, h in enumerate([200, 330, 270, 470]):
        x0 = cx + (-330 + i * 200) * scale - bw / 2
        b.rounded_rectangle([x0, cy + 380 * scale - h * scale, x0 + bw, cy + 380 * scale], radius=int(26 * scale), fill=70)

    base.paste((205, 214, 230), mask=bars)

    # glow under gold parts
    glow = Image.new("L", (S, S), 0)
    glow.paste(255, mask=mask)
    glow.paste(255, mask=line)
    glow = glow.filter(ImageFilter.GaussianBlur(60 * scale))
    base.paste((245, 179, 1), mask=glow.point(lambda v: int(v * 0.45)))

    gold = gold_fill(S)
    base.paste(gold, mask=mask)
    base.paste(gold, mask=line)

    # the ball in play: bright node at the end of the line
    ex, ey = pts[-1]
    halo = Image.new("L", (S, S), 0)
    hd = ImageDraw.Draw(halo)
    hr = 190 * scale
    hd.ellipse([ex - hr, ey - hr, ex + hr, ey + hr], fill=255)
    halo = halo.filter(ImageFilter.GaussianBlur(70 * scale))
    base.paste((255, 226, 140), mask=halo.point(lambda v: int(v * 0.75)))
    d = ImageDraw.Draw(base)
    br = 92 * scale
    d.ellipse([ex - br, ey - br, ex + br, ey + br], fill=(255, 246, 214))
    # seam on the ball
    sw = int(13 * scale)
    for off in (-0.16, 0.16):
        d.arc([ex - br * (1.9 - off * 2), ey - br * 1.6, ex + br * (0.35 + off * 2), ey + br * 1.6], -38, 38, fill=(224, 92, 40), width=sw)
    return base

def out(img, path, size):
    img.resize((size, size), Image.LANCZOS).save(path, optimize=True)

if __name__ == "__main__":
    dst = sys.argv[1]
    full = draw_mark(scale=0.86)
    mask_safe = draw_mark(scale=0.70)
    out(full, f"{dst}/logo.png", 512)
    out(full, f"{dst}/logo-192.png", 192)
    out(full, f"{dst}/apple-touch-icon.png", 180)
    out(full, f"{dst}/favicon-32.png", 32)
    out(mask_safe, f"{dst}/logo-maskable.png", 512)
    out(full, f"{dst}/preview-1024.png", 1024)
