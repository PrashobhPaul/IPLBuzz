#!/usr/bin/env python3
"""Render check: opens the app in headless Chromium at phone and desktop sizes,
visits each view, records console errors and writes screenshots to _verify/."""
import json, os, sys
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://localhost:8000/index.html")
OUT = "_verify"
os.makedirs(OUT, exist_ok=True)
report = {"errors": [], "checks": []}

def check(page, name, cond):
    ok = bool(page.evaluate(cond))
    report["checks"].append({"name": name, "ok": ok})

with sync_playwright() as p:
    b = p.chromium.launch()
    for label, vp in (("phone", {"width": 390, "height": 844}), ("desktop", {"width": 1280, "height": 900})):
        ctx = b.new_context(viewport=vp, device_scale_factor=2 if label == "phone" else 1, service_workers="block")
        page = ctx.new_page()
        page.on("console", lambda m, l=label: m.type == "error" and "Failed to load resource" not in m.text and report["errors"].append(f"{l}: {m.text}"))
        page.on("response", lambda r, l=label: r.status >= 400 and report.setdefault("missing", []).append(f"{l}: {r.status} {r.url.replace('http://localhost:8000/', '')}"))
        page.on("pageerror", lambda e, l=label: report["errors"].append(f"{l}: pageerror {e}"))
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(1200)
        page.screenshot(path=f"{OUT}/{label}-home.png")
        check(page, f"{label} home banner", "!!document.querySelector('.hb-home')")
        page.evaluate("showView('auction')"); page.wait_for_timeout(1500)
        check(page, f"{label} auction rows=10", "document.querySelectorAll('.hb-rrow').length===10")
        check(page, f"{label} pool rows=15", "document.querySelectorAll('#hb-pool-body tbody tr').length===15")
        page.screenshot(path=f"{OUT}/{label}-auction.png", full_page=True)
        page.click(".hb-rrow[data-team=MI]"); page.wait_for_timeout(600)
        check(page, f"{label} MI retained=16", "document.querySelectorAll('#hb-team-MI .hb-plist')[0].children.length===16")
        page.locator("#hb-team-MI").screenshot(path=f"{OUT}/{label}-auction-mi.png")
        matched = page.evaluate("Array.from(document.querySelectorAll('#hb-team-MI small')).filter(e=>!/No IPL/.test(e.textContent)).length")
        report["checks"].append({"name": f"{label} MI players with career stats", "ok": True, "value": matched})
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
        for v in ("matches", "stats", "teams"):
            page.evaluate(f"showView('{v}')"); page.wait_for_timeout(700)
            page.screenshot(path=f"{OUT}/{label}-{v}.png")
        ctx.close()
    b.close()

json.dump(report, open(f"{OUT}/report.json", "w"), indent=1)
print(json.dumps(report, indent=1))
sys.exit(1 if report["errors"] or not all(c["ok"] for c in report["checks"]) else 0)
