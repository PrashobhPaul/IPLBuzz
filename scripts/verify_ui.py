#!/usr/bin/env python3
"""Render check: opens the app in headless Chromium at phone and desktop sizes,
visits each view, records console errors and writes screenshots to _verify/."""
import json, os, re, sys
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://localhost:8000/index.html")
OUT = "_verify"
os.makedirs(OUT, exist_ok=True)
report = {"errors": [], "checks": [], "missing": [], "optionalMissing": []}

# Player photos are optional by design: playerPhoto() in index.html requests
# players/<Name>.jpg and swaps in initials on error. Any other HTTP error
# (data JSON, CSV, script, style, logo) fails the check.
OPTIONAL = re.compile(r"^players/[^/]+\.jpg$")

def on_response(r, label):
    if r.status < 400:
        return
    path = r.url.replace("http://localhost:8000/", "")
    key = "optionalMissing" if OPTIONAL.match(path) else "missing"
    report[key].append(f"{label}: {r.status} {path}")

def check(page, name, cond):
    ok = bool(page.evaluate(cond))
    report["checks"].append({"name": name, "ok": ok})

with sync_playwright() as p:
    b = p.chromium.launch()
    for label, vp in (("phone", {"width": 390, "height": 844}), ("desktop", {"width": 1280, "height": 900})):
        ctx = b.new_context(viewport=vp, device_scale_factor=2 if label == "phone" else 1, service_workers="block")
        page = ctx.new_page()
        page.on("console", lambda m, l=label: m.type == "error" and "Failed to load resource" not in m.text and report["errors"].append(f"{l}: {m.text}"))
        page.on("response", lambda r, l=label: on_response(r, l))
        page.on("pageerror", lambda e, l=label: report["errors"].append(f"{l}: pageerror {e}"))
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(1200)
        page.screenshot(path=f"{OUT}/{label}-home.png")
        check(page, f"{label} home banner", "!!document.querySelector('.hb-home')")
        page.evaluate("showView('auction')"); page.wait_for_timeout(1500)
        check(page, f"{label} auction rows=10", "document.querySelectorAll('.hb-rrow').length===10")
        check(page, f"{label} pool rows=15", "document.querySelectorAll('#hb-pool-body tbody tr').length===15")
        page.screenshot(path=f"{OUT}/{label}-auction.png", full_page=True)
        # 2027 fair prices: priced pool, a sort, team targets, refresh stamp, method note
        check(page, f"{label} fair prices: refresh stamp", "/Data refreshed/.test(document.querySelector('.fp-stamp')?.textContent||'')")
        check(page, f"{label} fair prices: top rows priced", "Array.from(document.querySelectorAll('#hb-pool-body tbody tr')).slice(0,5).every(r=>/₹/.test(r.querySelector('td.n')?.textContent||''))")
        check(page, f"{label} fair prices: 10 team target cards", "document.querySelectorAll('.fp-team').length===10")
        check(page, f"{label} fair prices: how-it-works note", "/How fair prices work/.test(document.body.textContent)")
        page.locator("#hb-pool-body").screenshot(path=f"{OUT}/{label}-auction-pool.png")
        page.click("#hb-pool-sort [data-v=value]"); page.wait_for_timeout(300)
        check(page, f"{label} fair prices: sort by value", "document.querySelector('#hb-pool-sort .on')?.getAttribute('data-v')==='value'")
        page.click("#hb-pool-sort [data-v=fair]"); page.wait_for_timeout(300)
        page.locator(".fp-grid").screenshot(path=f"{OUT}/{label}-auction-targets.png")
        page.click(".hb-rrow[data-team=MI]"); page.wait_for_timeout(600)
        check(page, f"{label} MI retained=16", "document.querySelectorAll('#hb-team-MI .hb-plist')[0].children.length===16")
        page.locator("#hb-team-MI").screenshot(path=f"{OUT}/{label}-auction-mi.png")
        matched = page.evaluate("Array.from(document.querySelectorAll('#hb-team-MI small')).filter(e=>!/No IPL/.test(e.textContent)).length")
        report["checks"].append({"name": f"{label} MI players with career stats", "ok": True, "value": matched})
        # auction report cards: both auctions, a team opened in each
        page.click("#hb-auc-tabs [data-t=report]"); page.wait_for_timeout(1500)
        check(page, f"{label} report 2025 team cards=10", "document.querySelectorAll('.rc-card').length===10")
        check(page, f"{label} report 2025 steals and busts", "document.querySelectorAll('.rc-li').length>=6")
        page.screenshot(path=f"{OUT}/{label}-report-2025.png", full_page=True)
        page.click(".rc-card[data-team=DC]"); page.wait_for_timeout(600)
        check(page, f"{label} report 2025 DC: Harry Brook replaced, not graded",
              "Array.from(document.querySelectorAll('#rc-slot-DC tr')).some(r=>/Harry Brook/.test(r.textContent)&&/Did not play · replaced/.test(r.textContent))")
        page.locator("#rc-slot-DC").screenshot(path=f"{OUT}/{label}-report-2025-dc.png")
        page.click(".rc-card[data-team=CSK]"); page.wait_for_timeout(600)
        check(page, f"{label} report 2025 CSK: Ruturaj Gaikwad partial season",
              "Array.from(document.querySelectorAll('#rc-slot-CSK tr')).some(r=>/Ruturaj Gaikwad/.test(r.textContent)&&/Partial season/.test(r.textContent))")
        page.click("#rc-year [data-y='2026']"); page.wait_for_timeout(1500)
        check(page, f"{label} report 2026 team cards=10", "document.querySelectorAll('.rc-card').length===10 && /2026/.test(document.querySelector('#hb-auc-body .hb-kicker').textContent)")
        page.screenshot(path=f"{OUT}/{label}-report-2026.png", full_page=True)
        page.click(".rc-card[data-team=KKR]"); page.wait_for_timeout(600)
        check(page, f"{label} report 2026 KKR buys listed", "document.querySelectorAll('#rc-slot-KKR tbody tr').length>=13")
        page.locator("#rc-slot-KKR").screenshot(path=f"{OUT}/{label}-report-2026-kkr.png")
        page.click("#hb-auc-tabs [data-t=live]"); page.wait_for_timeout(1200)
        check(page, f"{label} back to live auction tab", "document.querySelectorAll('.hb-rrow').length===10")
        page.evaluate("showView('history')"); page.wait_for_timeout(1500)
        check(page, f"{label} history seasons=19", "document.querySelectorAll('.hb-season').length===19")
        page.screenshot(path=f"{OUT}/{label}-history.png", full_page=True)
        # season switch: 2025 must load its own 74 fixtures and champion
        if page.evaluate("CONFIG.seasons.length") > 1:
            page.select_option("#season-select", "2025"); page.wait_for_timeout(1500)
            check(page, f"{label} 2025 season loaded", "CONFIG.season==='2025' && MATCHES.length===74")
            page.evaluate("showView('matches')"); page.wait_for_timeout(700)
            page.screenshot(path=f"{OUT}/{label}-2025-matches.png")
            page.evaluate("showView('teams')"); page.wait_for_timeout(700)
            page.screenshot(path=f"{OUT}/{label}-2025-teams.png")
            page.select_option("#season-select", "2026"); page.wait_for_timeout(1500)
            check(page, f"{label} back to 2026", "CONFIG.season==='2026' && MATCHES.length===74")
        photos = set()
        for v in ("matches", "stats", "teams"):
            page.evaluate(f"showView('{v}')"); page.wait_for_timeout(700)
            page.screenshot(path=f"{OUT}/{label}-{v}.png")
            photos.update(page.evaluate("Array.from(document.querySelectorAll('img.pimg')).filter(i=>i.complete&&i.naturalWidth>0).map(i=>i.alt)"))
        # Several squad players have photos in players/, so at least one must load;
        # none loading means the photo URL mapping is broken.
        report["checks"].append({"name": f"{label} player photos loaded", "ok": len(photos) > 0, "value": sorted(photos)})
        ctx.close()
    b.close()

report["optionalMissing"] = sorted(set(report["optionalMissing"]))
failed = report["errors"] or report["missing"] or not all(c["ok"] for c in report["checks"])
json.dump(report, open(f"{OUT}/report.json", "w"), indent=1)
print(json.dumps(report, indent=1))
print("RENDER CHECK FAILED" if failed else "Render check passed")
sys.exit(1 if failed else 0)
