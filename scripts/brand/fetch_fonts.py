#!/usr/bin/env python3
"""Download the app's three typefaces so the app serves them itself.

Teko, DM Sans and Barlow Condensed are open fonts (SIL Open Font License 1.1, see fonts/OFL.txt).
Serving them from this site means no third-party request on every visit, the service worker can
keep them for offline use, and the Android app shows the right type on first launch.

Writes fonts/*.woff2 (Latin and Latin Extended, which carries the rupee sign) and fonts/fonts.css.
index.html carries a copy of fonts.css inline; paste it again if this script changes the output.

    python scripts/brand/fetch_fonts.py
"""
import os, re, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "fonts")
CSS = ("https://fonts.googleapis.com/css2?family=Teko:wght@500;600;700&family=DM+Sans:wght@400;500"
       "&family=Barlow+Condensed:wght@400;600;700&display=swap")
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36"


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60).read()


def main():
    os.makedirs(OUT, exist_ok=True)
    css = get(CSS).decode()
    faces, files = {}, {}
    for subset, body in re.findall(r"/\* ([a-z-]+) \*/\s*@font-face \{(.*?)\}", css, re.S):
        if subset not in ("latin", "latin-ext"):
            continue
        fam = re.search(r"font-family: '([^']+)'", body).group(1)
        weight = re.search(r"font-weight: ([\d ]+);", body).group(1)
        url = re.search(r"url\((https://[^)]+)\)", body).group(1)
        rng = re.search(r"unicode-range: ([^;]+);", body).group(1)
        slug = fam.lower().replace(" ", "-")
        variable = sum(1 for s2, b2 in re.findall(r"/\* ([a-z-]+) \*/\s*@font-face \{(.*?)\}", css, re.S) if url in b2) > 1
        name = f"{slug}-{'var' if variable else weight}-{subset}.woff2"
        files[name] = url
        faces.setdefault((fam, name, rng), []).append(int(weight))
    for name, url in sorted(files.items()):
        data = get(url)
        open(os.path.join(OUT, name), "wb").write(data)
        print(f"{name:42} {len(data):>7} bytes")
    lines = []
    for (fam, name, rng), weights in sorted(faces.items()):
        w = f"{min(weights)} {max(weights)}" if len(weights) > 1 else str(weights[0])
        lines.append(f"@font-face{{font-family:'{fam}';font-style:normal;font-weight:{w};font-display:swap;"
                     f"src:url(fonts/{name}) format('woff2');unicode-range:{rng.replace(' ', '')}}}")
    open(os.path.join(OUT, "fonts.css"), "w").write("\n".join(lines) + "\n")
    print(f"fonts.css: {len(lines)} faces")


if __name__ == "__main__":
    main()
