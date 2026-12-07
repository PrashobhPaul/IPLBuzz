"""Overlytix team crests: original medallions drawn in code.
Each crest = metallic ring in the team's accent colour, a field in the team's
main colour, a city landmark drawn as a soft silhouette, and the team
abbreviation. No franchise logo shapes, symbols or lettering are used."""
import math, sys, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

S = 1024
C = S / 2
FONT = os.environ.get("CREST_FONT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Teko.ttf"))

TEAMS = {
    # code: (main, accent, landmark)
    "CSK": ("#F5C518", "#1C4E9D", "lighthouse"),
    "MI": ("#0A4DA2", "#D6B04C", "gateway"),
    "RCB": ("#C8102E", "#1E1E1E", "dome"),
    "KKR": ("#3B2470", "#D4AF37", "bridge"),
    "SRH": ("#F26522", "#1E1E1E", "charminar"),
    "DC": ("#17479E", "#E1262D", "minar"),
    "PBKS": ("#D71920", "#D9DCE1", "wheat"),
    "RR": ("#E4187F", "#254AA5", "fort"),
    "GT": ("#1B2951", "#C8A45A", "kite"),
    "LSG": ("#0B66B8", "#F28B00", "darwaza"),
}

def rgb(h): h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
def mix(a, b, t): return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))
def lum(c):
    v = [x / 255 for x in c]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

def radial(size, inner, outer, cx=0.42, cy=0.32, r=0.85):
    y, x = np.mgrid[0:size, 0:size] / size
    d = np.clip(np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r, 0, 1)
    a = np.array(inner) * (1 - d[..., None]) + np.array(outer) * d[..., None]
    return Image.fromarray(a.astype(np.uint8), "RGB")

def metallic(size, base):
    """Conic-ish metallic sheen of a base colour."""
    y, x = np.mgrid[0:size, 0:size] - size / 2
    ang = np.arctan2(y, x)
    t = (np.sin(ang * 2 + 0.8) * 0.5 + 0.5) ** 1.5
    hi = np.array(mix(base, (255, 255, 255), 0.6)); lo = np.array(mix(base, (0, 0, 0), 0.35))
    a = lo * (1 - t[..., None]) + hi * t[..., None]
    return Image.fromarray(a.astype(np.uint8), "RGB")

# ---------- landmarks: draw white on an L mask, coordinates in a 1000 box ----------
def T(x, y):  # landmark box is centred, upper part of the medallion
    return (C + (x - 500) * 0.56, C - 125 + (y - 500) * 0.56)

def poly(d, pts): d.polygon([T(*p) for p in pts], fill=255)
def rect(d, x0, y0, x1, y1): d.rectangle([T(x0, y0), T(x1, y1)], fill=255)
def ell(d, x0, y0, x1, y1, fill=255): d.ellipse([T(x0, y0), T(x1, y1)], fill=fill)
def line(d, pts, w): d.line([T(*p) for p in pts], fill=255, width=int(w * 0.56))

def lighthouse(d):
    poly(d, [(430, 820), (570, 820), (540, 330), (460, 330)])
    for y in (440, 560, 680):  # bands cut out
        d.polygon([T(400, y), T(600, y), T(600, y + 40), T(400, y + 40)], fill=0)
    poly(d, [(430, 820), (570, 820), (540, 330), (460, 330)]) if False else None
    rect(d, 445, 300, 555, 330); rect(d, 465, 230, 535, 300)
    poly(d, [(455, 230), (545, 230), (500, 180)])
    for a in (-165, -15):  # beams
        r = math.radians(a)
        poly(d, [(500, 265), (500 + 300 * math.cos(r - 0.07), 265 + 300 * math.sin(r - 0.07)),
                 (500 + 300 * math.cos(r + 0.07), 265 + 300 * math.sin(r + 0.07))])

def gateway(d):
    rect(d, 260, 470, 740, 820)
    d.ellipse([T(400, 520), T(600, 760)], fill=0); d.rectangle([T(400, 640), T(600, 820)], fill=0)
    for x in (260, 680):
        rect(d, x, 380, x + 60, 470); ell(d, x - 5, 340, x + 65, 410)
    rect(d, 330, 430, 670, 470)
    for x in (300, 380, 620, 700):
        d.ellipse([T(x - 22, 560), T(x + 22, 640)], fill=0)

def dome(d):
    rect(d, 180, 640, 820, 820)
    for x in range(210, 800, 60):
        d.rectangle([T(x, 680), T(x + 22, 800)], fill=0)
    poly(d, [(170, 640), (830, 640), (500, 560)])
    rect(d, 420, 470, 580, 560)
    d.pieslice([T(400, 330), T(600, 610)], 180, 360, fill=255)
    rect(d, 494, 270, 506, 340); ell(d, 485, 255, 515, 285)

def bridge(d):
    rect(d, 120, 640, 880, 670)
    for x in (300, 700):
        rect(d, x - 22, 300, x + 22, 760)
    line(d, [(120, 640), (300, 330), (500, 560), (700, 330), (880, 640)], 22)
    line(d, [(300, 330), (500, 470), (700, 330)], 14)
    for x in range(150, 860, 50):
        yy = 640
        line(d, [(x, yy), (x + 25, yy - 60)], 8)

def charminar(d):
    rect(d, 260, 520, 740, 820)
    d.ellipse([T(400, 560), T(600, 760)], fill=0); d.rectangle([T(400, 660), T(600, 820)], fill=0)
    for x in (250, 700):
        rect(d, x, 260, x + 50, 820)
        for y in (330, 430):
            rect(d, x - 12, y, x + 62, y + 18)
        ell(d, x - 8, 220, x + 58, 280)
        rect(d, x + 22, 180, x + 28, 222)
    rect(d, 300, 490, 700, 520)

def minar(d):
    poly(d, [(420, 820), (580, 820), (535, 220), (465, 220)])
    for y in (340, 470, 600, 720):
        rect(d, 405 + (820 - y) * 0.03, y, 595 - (820 - y) * 0.03, y + 22)
    ell(d, 470, 180, 530, 240)
    for k in range(4):
        y = 280 + k * 130
        d.line([T(445, y), T(555, y + 60)], fill=0, width=int(10 * 0.62))

def wheat(d):
    for k, ang in enumerate((-22, 0, 22)):
        r = math.radians(ang - 90)
        x0, y0 = 500, 820
        x1, y1 = x0 + 560 * math.cos(r), y0 + 560 * math.sin(r)
        line(d, [(x0, y0), (x1, y1)], 14)
        for i in range(6):
            t = 0.45 + i * 0.09
            px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            for side in (-1, 1):
                rr = r + side * 0.55
                cx, cy = px + 38 * math.cos(rr), py + 38 * math.sin(rr)
                pts = []
                for a in range(0, 360, 20):
                    aa = math.radians(a)
                    ex, ey = 34 * math.cos(aa), 15 * math.sin(aa)
                    pts.append((cx + ex * math.cos(rr) - ey * math.sin(rr), cy + ex * math.sin(rr) + ey * math.cos(rr)))
                poly(d, pts)
        ell(d, x1 - 18, y1 - 30, x1 + 18, y1 + 30)

def fort(d):
    ell(d, 380, 190, 620, 430, fill=170)  # sun
    rect(d, 150, 560, 850, 820)
    for x in range(150, 850, 70):
        rect(d, x, 520, x + 40, 560)
    for x in (230, 700):
        rect(d, x, 440, x + 70, 820)
        for xx in range(x, x + 70, 25):
            rect(d, xx, 410, xx + 14, 440)
    d.ellipse([T(440, 640), T(560, 760)], fill=0); d.rectangle([T(440, 700), T(560, 820)], fill=0)
    # dunes below handled by field

def kite(d):
    poly(d, [(500, 170), (700, 430), (500, 760), (300, 430)])
    d.line([T(500, 170), T(500, 760)], fill=0, width=int(12 * 0.62))
    d.line([T(300, 430), T(700, 430)], fill=0, width=int(12 * 0.62))
    poly(d, [(500, 740), (560, 820), (440, 820)])
    pts = [(500 + 60 * math.sin(i / 3.0), 820 + i * 12) for i in range(0, 12)]
    line(d, [(500, 760)] + [(580 + 40 * math.sin(i / 2), 780 + i * 6) for i in range(10)], 8)

def darwaza(d):
    rect(d, 200, 560, 800, 820)
    d.ellipse([T(360, 380), T(640, 760)], fill=255)
    poly(d, [(330, 560), (670, 560), (500, 250)])
    d.ellipse([T(410, 520), T(590, 760)], fill=0); d.rectangle([T(410, 640), T(590, 820)], fill=0)
    for x in (200, 760):
        rect(d, x, 470, x + 40, 820); ell(d, x - 10, 440, x + 50, 500)
    ell(d, 482, 210, 518, 260)

LANDMARKS = dict(lighthouse=lighthouse, gateway=gateway, dome=dome, bridge=bridge, charminar=charminar,
                 minar=minar, wheat=wheat, fort=fort, kite=kite, darwaza=darwaza)

def crest(code, main, accent, landmark, style=None):
    style = style or {}
    main, accent = rgb(main), rgb(accent)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    disc = Image.new("L", (S, S), 0); ImageDraw.Draw(disc).ellipse([8, 8, S - 8, S - 8], fill=255)

    # outer metallic ring (accent), with a thin bright edge
    ring = metallic(S, accent)
    img.paste(ring, mask=disc)
    # inner field
    R1 = 44
    field_m = Image.new("L", (S, S), 0); ImageDraw.Draw(field_m).ellipse([R1, R1, S - R1, S - R1], fill=255)
    field = radial(S, mix(main, (255, 255, 255), 0.22), mix(main, (0, 0, 0), 0.45))
    img.paste(field, mask=field_m)
    dr = ImageDraw.Draw(img)
    dr.ellipse([R1 - 6, R1 - 6, S - R1 + 6, S - R1 + 6], outline=mix(accent, (255, 255, 255), 0.5) + (255,), width=6)
    dr.ellipse([R1 + 18, R1 + 18, S - R1 - 18, S - R1 - 18], outline=mix(main, (255, 255, 255), 0.45) + (110,), width=4)

    light_field = lum(main) > 0.45
    ink = (14, 28, 58) if light_field else (255, 255, 255)

    # landmark silhouette
    lm = Image.new("L", (S, S), 0)
    LANDMARKS[landmark](ImageDraw.Draw(lm))
    lm = Image.composite(lm, Image.new("L", (S, S), 0), field_m)
    glow = lm.filter(ImageFilter.GaussianBlur(18))
    top_c = mix(main, (255, 255, 255), 0.85) if not light_field else mix(main, (10, 22, 50), 0.75)
    bot_c = mix(main, (255, 255, 255), 0.35) if not light_field else mix(main, (10, 22, 50), 0.35)
    yy = np.linspace(0, 1, S)[:, None].repeat(S, 1)
    t = np.clip((yy - 0.12) / 0.5, 0, 1)[..., None]
    grad = Image.fromarray((np.array(top_c) * (1 - t) + np.array(bot_c) * t).astype(np.uint8), "RGB")
    if style.get("rays"):
        rays = Image.new("L", (S, S), 0); rd = ImageDraw.Draw(rays)
        cx0, cy0 = T(500, 470)
        for k in range(24):
            a0 = math.radians(k * 15); a1 = math.radians(k * 15 + 6)
            rd.polygon([(cx0, cy0), (cx0 + 700 * math.cos(a0), cy0 + 700 * math.sin(a0)), (cx0 + 700 * math.cos(a1), cy0 + 700 * math.sin(a1))], fill=255)
        rays = Image.composite(rays.filter(ImageFilter.GaussianBlur(3)), Image.new("L", (S, S), 0), field_m)
        img.paste((255, 255, 255, 255), mask=rays.point(lambda v: int(v * style["rays"])))
    img.paste(mix(main, (255, 255, 255), 0.5) + (255,), mask=glow.point(lambda v: int(v * 0.30)))
    fill = style.get("landmark")
    if fill == "foil":
        y2, x2 = np.mgrid[0:S, 0:S] / S
        tt = (0.5 + 0.5 * np.sin((x2 * 1.3 - y2 * 2.2) * math.pi * 1.6)) ** 1.4
        g0 = np.array(style.get("foil", (232, 186, 74)))
        foil = (g0 * 0.55) * (1 - tt[..., None]) + np.minimum(255, g0 * 1.25 + 40) * tt[..., None]
        img.paste(Image.fromarray(np.clip(foil, 0, 255).astype(np.uint8), "RGB"), mask=lm)
    elif fill == "solid":
        img.paste(style["solid"] + (255,), mask=lm)
    else:
        img.paste(grad, mask=lm.point(lambda v: int(v * 0.92)))
    if style.get("bevel"):
        b = np.asarray(lm.filter(ImageFilter.GaussianBlur(5))).astype(float)
        gy, gx = np.gradient(b); sh = -(gx + gy) * 0.7
        mm = np.asarray(lm) / 255.0
        hi = Image.fromarray((np.clip(sh * 3, 0, 255) * mm * 0.6).astype(np.uint8))
        lo = Image.fromarray((np.clip(-sh * 3, 0, 255) * mm * 0.6).astype(np.uint8))
        img.paste((255, 255, 235, 255), mask=hi); img.paste((0, 0, 0, 255), mask=lo)
        sh_m = lm.filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * 0.35))
        # drop shadow under landmark (drawn under by re-pasting landmark on top is costly; light touch)

    # lower band for the abbreviation
    band = Image.new("L", (S, S), 0)
    bd = ImageDraw.Draw(band)
    bd.rectangle([0, 610, S, S], fill=255)
    band = Image.composite(band, Image.new("L", (S, S), 0), field_m)
    band_col = mix(main, (0, 0, 0), 0.5) if not light_field else mix(main, (0, 0, 0), 0.08)
    img.paste(band_col + (235,), mask=band)
    dr.line([(R1 + 10, 610), (S - R1 - 10, 610)], fill=accent + (255,), width=10)

    # abbreviation
    size = {2: 330, 3: 300, 4: 250}[len(code)]
    f = ImageFont.truetype(FONT, size); f.set_variation_by_name("Bold")
    tw = dr.textlength(code, font=f)
    x, y = C - tw / 2, 850
    shadow = Image.new("L", (S, S), 0)
    ImageDraw.Draw(shadow).text((x + 6, y + 8), code, font=f, anchor="ls", fill=200)
    shadow = shadow.filter(ImageFilter.GaussianBlur(8))
    img.paste((0, 0, 0, 255), mask=shadow.point(lambda v: int(v * 0.6)))
    txt = (255, 255, 255) if not light_field else (12, 26, 54)
    dr.text((x, y), code, font=f, anchor="ls", fill=txt + (255,))

    # top sheen
    sheen = Image.new("L", (S, S), 0)
    ImageDraw.Draw(sheen).ellipse([R1 + 40, R1 - 120, S - R1 - 40, C - 40], fill=255)
    sheen = Image.composite(sheen, Image.new("L", (S, S), 0), field_m).filter(ImageFilter.GaussianBlur(30))
    img.alpha_composite(Image.merge("RGBA", (Image.new("L", (S, S), 255),) * 3 + (sheen.point(lambda v: int(v * 0.10)),)))
    return img

if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for code, (m, a, l) in TEAMS.items():
        im = crest(code, m, a, l)
        im.resize((256, 256), Image.LANCZOS).save(f"{out}/{code.lower()}.png", optimize=True)
