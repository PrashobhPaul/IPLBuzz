"""Tiered Overlytix crests. Tier 1 (CSK) most ornate, then RCB, PBKS;
tier 'std' above average; tier 'plain' for MI and KKR."""
import math, sys, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops
import make_crests as M

S, C = M.S, M.C
TIER = {"CSK": 1, "RCB": 2, "PBKS": 3, "MI": 9, "KKR": 9}
CITY = {"CSK": "CHENNAI", "RCB": "BENGALURU", "PBKS": "PUNJAB"}
GOLD = (232, 186, 74)

def font(sz, w="Bold"):
    f = ImageFont.truetype(M.FONT, sz); f.set_variation_by_name(w); return f

def L(): return Image.new("L", (S, S), 0)

def gold_foil(base=GOLD, seed=1):
    y, x = np.mgrid[0:S, 0:S] / S
    t = 0.5 + 0.5 * np.sin((x * 1.3 - y * 2.2) * math.pi * 1.6)
    t = t ** 1.4
    hi = np.array(M.mix(base, (255, 248, 220), 0.75)); lo = np.array(M.mix(base, (70, 40, 5), 0.45))
    a = lo * (1 - t[..., None]) + hi * t[..., None]
    rng = np.random.default_rng(seed)
    a = a + rng.normal(0, 4, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")

def bevel(img, mask, depth=6, strength=0.55):
    """Lit-from-top-left bevel on a mask."""
    b = mask.filter(ImageFilter.GaussianBlur(depth))
    a = np.asarray(b).astype(float)
    gy, gx = np.gradient(a)
    shade = -(gx * 0.7 + gy * 0.7)
    hi = np.clip(shade * 3, 0, 255).astype(np.uint8)
    lo = np.clip(-shade * 3, 0, 255).astype(np.uint8)
    m = np.asarray(mask) / 255.0
    hi = Image.fromarray((hi * m * strength).astype(np.uint8)); lo = Image.fromarray((lo * m * strength).astype(np.uint8))
    img.paste((255, 255, 240, 255), mask=hi)
    img.paste((0, 0, 0, 255), mask=lo)

def guilloche(field_mask, colour, alpha=26, n=7):
    m = L(); d = ImageDraw.Draw(m)
    for k in range(n):
        pts = []
        for i in range(721):
            a = math.radians(i * 0.5)
            r = 300 + 40 * math.sin(a * 12 + k * 0.9) + 25 * math.cos(a * 7 - k)
            pts.append((C + r * math.cos(a), C - 120 + r * 0.9 * math.sin(a)))
        d.line(pts, fill=alpha, width=3)
    return ImageChops.multiply(m, field_mask)

def laurel(d, r=470, span=(200, 340), leaves=11, size=44, fill=255):
    # left and right branches, from bottom centre upward
    for side in (-1, 1):
        for i in range(leaves):
            t = i / (leaves - 1)
            ang = math.radians(90 + side * (25 + t * 95))
            px, py = C + r * math.cos(ang), C + r * math.sin(ang)
            tang = ang + side * math.pi / 2
            for k, off in enumerate((-0.6, 0.6)):
                la = tang + off * side
                sz = size * (1 - 0.35 * t)
                cx, cy = px + sz * 0.7 * math.cos(la), py + sz * 0.7 * math.sin(la)
                pts = []
                for a in range(0, 360, 15):
                    aa = math.radians(a)
                    ex, ey = sz * math.cos(aa), sz * 0.38 * math.sin(aa)
                    pts.append((cx + ex * math.cos(la) - ey * math.sin(la), cy + ex * math.sin(la) + ey * math.cos(la)))
                d.polygon(pts, fill=fill)
        # stem
        pts = [(C + r * math.cos(math.radians(90 + side * (25 + t * 95))), C + r * math.sin(math.radians(90 + side * (25 + t * 95)))) for t in np.linspace(0, 1, 40)]
        d.line(pts, fill=fill, width=9)

def ribbon(img, text, y=842, w=600, h=120, col=(150, 20, 30), tcol=(255, 240, 200)):
    m = L(); d = ImageDraw.Draw(m)
    # main band (slight arch)
    top = [(C - w / 2 + i * w / 40, y - h / 2 - 28 * math.sin(math.pi * i / 40)) for i in range(41)]
    bot = [(C + w / 2 - i * w / 40, y + h / 2 - 28 * math.sin(math.pi * (40 - i) / 40)) for i in range(41)]
    d.polygon(top + bot, fill=255)
    tails = L(); t = ImageDraw.Draw(tails)
    for side in (-1, 1):
        x0 = C + side * (w / 2 - 20)
        t.polygon([(x0, y - h / 2 + 30), (x0 + side * 120, y - h / 2 + 50), (x0 + side * 80, y + 10),
                   (x0 + side * 130, y + h / 2 + 40), (x0, y + h / 2 + 20)], fill=255)
    img.paste(M.mix(col, (0, 0, 0), 0.35) + (255,), mask=tails)
    bevel(img, tails, 5, 0.4)
    img.paste(col + (255,), mask=m)
    bevel(img, m, 6, 0.5)
    dr = ImageDraw.Draw(img)
    f = font(78, "SemiBold")
    spaced = "  ".join(text) if len(text) <= 7 else " ".join(text)
    tw = dr.textlength(spaced, font=f)
    dr.text((C - tw / 2, y + 26), spaced, font=f, anchor="ls", fill=tcol + (255,))

def stars(img, n, y=118, col=GOLD):
    d = ImageDraw.Draw(img)
    for i in range(n):
        x = C + (i - (n - 1) / 2) * 62
        yy = y + abs(i - (n - 1) / 2) * 10
        pts = []
        for k in range(10):
            r = 24 if k % 2 == 0 else 10
            a = math.radians(-90 + k * 36)
            pts.append((x + r * math.cos(a), yy + r * math.sin(a)))
        d.polygon(pts, fill=M.mix(col, (255, 255, 255), 0.35) + (255,))

def plain(code, main, accent):
    main, accent = M.rgb(main), M.rgb(accent)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.ellipse([16, 16, S - 16, S - 16], fill=M.mix(main, (0, 0, 0), 0.25) + (255,))
    d.ellipse([40, 40, S - 40, S - 40], outline=(200, 206, 220, 120), width=6)
    f = font({2: 340, 3: 300}.get(len(code), 250))
    tw = d.textlength(code, font=f)
    d.text((C - tw / 2, C + 110), code, font=f, anchor="ls", fill=(235, 238, 246, 255))
    return img

def ornate(code, main, accent, landmark, tier):
    main_c, accent_c = M.rgb(main), M.rgb(accent)
    light = M.lum(main_c) > 0.45
    style = {"bevel": True}
    if tier == 1:
        style.update(landmark="solid", solid=M.mix(accent_c, (0, 0, 0), 0.15), rays=0.10)
    elif tier in (2, 3):
        style.update(landmark="foil", foil=(232, 186, 74) if tier == 2 else (215, 220, 230), rays=0.06)
    base = M.crest(code, main, accent, landmark, style)
    if tier >= 4:
        # above average: bevelled landmark, gold hairline rim, guilloche
        img = base.copy()
        fm = L(); ImageDraw.Draw(fm).ellipse([90, 70, S - 90, 610], fill=255)
        img.paste((255, 255, 255, 255), mask=guilloche(fm, None, alpha=30))
        rim = L(); ImageDraw.Draw(rim).ellipse([10, 10, S - 10, S - 10], outline=255, width=10)
        img.paste(gold_foil((225, 190, 110), 7), mask=rim)
        return img
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # shrink core to leave room for wreath/ribbon
    core_scale = {1: 0.80, 2: 0.82, 3: 0.84}[tier]
    cs = int(S * core_scale)
    core = base.resize((cs, cs), Image.LANCZOS)
    # outer gold rim
    rim = L(); ImageDraw.Draw(rim).ellipse([C - cs / 2 - 26, C - cs / 2 - 46, C + cs / 2 + 26, C + cs / 2 + 6], fill=255)
    foil = gold_foil(GOLD if tier < 3 else (205, 210, 220), seed=tier)
    if tier == 1:
        # laurel wreath behind
        lw = L(); laurel(ImageDraw.Draw(lw), r=cs / 2 + 40, leaves=12, size=50)
        img.paste(foil, mask=lw); bevel(img, lw, 4, 0.6)
    img.paste(foil, mask=rim); bevel(img, rim, 10, 0.5)
    # engraved ticks on rim
    d = ImageDraw.Draw(img)
    for i in range(72):
        a = math.radians(i * 5)
        r0, r1 = cs / 2 + 4, cs / 2 + 18
        cy = C - 20
        d.line([(C + r0 * math.cos(a), cy + r0 * math.sin(a)), (C + r1 * math.cos(a), cy + r1 * math.sin(a))],
               fill=M.mix(GOLD, (60, 35, 5), 0.6) + (150,), width=3)
    img.alpha_composite(core, (int(C - cs / 2), int(C - cs / 2 - 20)))
    # guilloche over the field (inside core)
    fm = L(); ImageDraw.Draw(fm).ellipse([C - cs / 2 + 40, C - cs / 2 + 20, C + cs / 2 - 40, C + 70], fill=255)
    g = guilloche(fm, (255, 255, 255), alpha=40 if tier == 1 else 28)
    img.paste((255, 240, 200, 255) if tier == 1 else (255, 255, 255, 255), mask=g)
    if tier <= 2:
        stars(img, {"CSK": 5, "RCB": 2}.get(code, 0), y=28)  # one star per IPL title
    ribbon(img, CITY[code], y=900 if tier == 1 else 905,
           col=M.mix(accent_c, (0, 0, 0), 0.1) if tier != 1 else (28, 62, 140),
           tcol=(255, 236, 170))
    return img

def build(out):
    os.makedirs(out, exist_ok=True)
    for code, (m, a, l) in M.TEAMS.items():
        t = TIER.get(code, 5)
        im = plain(code, m, a) if t == 9 else ornate(code, m, a, l, t)
        im.resize((256, 256), Image.LANCZOS).save(f"{out}/{code.lower()}.png", optimize=True)

if __name__ == "__main__":
    build(sys.argv[1])
