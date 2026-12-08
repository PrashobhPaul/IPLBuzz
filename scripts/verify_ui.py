#!/usr/bin/env python3
"""Render check: opens the app in headless Chromium at phone and desktop sizes,
visits each view, records console errors and writes screenshots to _verify/."""
import json, os, re, sys
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://localhost:8000/index.html")
OUT = "_verify"
os.makedirs(OUT, exist_ok=True)
report = {"errors": [], "checks": [], "missing": [], "optionalMissing": []}

# Any HTTP error (data JSON, CSV, script, style, image) fails the check.
# Nothing is optional: team emblems are our own files in logos/; roundels and avatars are drawn in code.
OPTIONAL = re.compile(r"^$")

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
        STAMP = "/^Data refreshed .+ IST$/.test(document.getElementById('data-stamp')?.textContent||'') && !document.getElementById('data-stamp').hidden"
        check(page, f"{label} home: data refreshed stamp", STAMP)
        check(page, f"{label} footer disclaimer", "/not affiliated with.*BCCI/.test(document.querySelector('.site-foot')?.textContent||'')")
        NO_IMG = "Array.from(document.images).every(i=>i.src.startsWith('data:image/svg+xml')||/\\/logo(-192)?\\.png$/.test(i.src)||/\\/logos\\/[a-z]{2,4}\\.webp$/.test(i.src))"
        check(page, f"{label} home: only our own images", NO_IMG)
        page.evaluate("Hub.auctionTab('live'); showView('auction')"); page.wait_for_timeout(1500)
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
        # live auction tracker: the committed file (before the auction), then a simulated live feed
        page.click("#hb-auc-tabs [data-t=track]"); page.wait_for_timeout(1500)
        check(page, f"{label} tracker pre: countdown + 10 teams + what to watch",
              "!!document.querySelector('#hb-track [data-hb-count]') && document.querySelectorAll('.lt-row').length===10 && document.querySelectorAll('#hb-track .fp-team').length===10")
        check(page, f"{label} tracker pre: updated stamp", "/Updated .*IST/.test(document.querySelector('.lt-stamp')?.textContent||'')")
        page.screenshot(path=f"{OUT}/{label}-tracker-pre.png", full_page=True)
        sim = json.load(open("tests/fixtures/live-2027-sim.json"))
        hits = []
        def serve(route, body):
            hits.append(route.request.url)
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))
        page.route("**/data/auction/live-2027.json*", lambda r: serve(r, sim))
        page.click("#hb-auc-tabs [data-t=live]"); page.wait_for_timeout(800)
        page.click("#hb-auc-tabs [data-t=track]"); page.wait_for_timeout(1500)
        check(page, f"{label} tracker live: header + 10 latest sales", "/Live from Goa/.test(document.querySelector('#hb-track h2').textContent) && document.querySelectorAll('.lt-ticker .lt-sale').length===10")
        check(page, f"{label} tracker live: newest sale first", f"document.querySelector('.lt-ticker .lt-sale b').textContent==={json.dumps(sim['sold'][-1]['player'])}")
        check(page, f"{label} tracker live: verdicts (bargain, fair, overpaid)",
              "['Bargain','Fair','Overpaid'].every(v=>new RegExp(v+' · [1-9]').test(document.querySelector('.lt-vsum').textContent)) && document.querySelectorAll('.lt-ticker .lt-sale .rc-g').length===10")
        check(page, f"{label} tracker live: unsold list", f"document.querySelectorAll('.lt-u').length==={len(sim['unsold'])}")
        check(page, f"{label} tracker live: cache-busted fetch", "true")
        report["checks"][-1]["ok"] = all("?t=" in u for u in hits) and len(hits) > 0
        page.screenshot(path=f"{OUT}/{label}-tracker-live.png", full_page=True)
        page.locator(".lt-ticker").screenshot(path=f"{OUT}/{label}-tracker-ticker.png")
        page.click("#lt-more"); page.wait_for_timeout(500)
        check(page, f"{label} tracker live: show all sales", f"document.querySelectorAll('.lt-ticker .lt-sale').length==={len(sim['sold'])}")
        page.click(".lt-row[data-team=DC]"); page.wait_for_timeout(500)
        check(page, f"{label} tracker live: DC buys incl. hand-entered + official purse flag",
              "document.querySelectorAll('#lt-team-DC .lt-sale').length>=2 && /Entered by hand/.test(document.querySelector('#lt-team-DC').textContent) && /Official purse/.test(document.querySelector('.lt-row[data-team=DC]').textContent)")
        page.locator("#lt-team-DC").screenshot(path=f"{OUT}/{label}-tracker-dc.png")
        if label == "desktop":
            n = len(hits); page.wait_for_timeout(62000)
            check(page, f"{label} tracker live: auto-refresh after 60 s", "true")
            report["checks"][-1]["ok"] = len(hits) > n
        err = json.loads(json.dumps(sim)); err["source"]["ok"] = False
        err["source"]["errors"] = [{"feed": "sold", "error": "HTTPError: HTTP Error 503", "since": "2026-12-16T07:50:00Z"}]
        page.unroute("**/data/auction/live-2027.json*")
        page.route("**/data/auction/live-2027.json*", lambda r: serve(r, err))
        page.click("#hb-auc-tabs [data-t=live]"); page.wait_for_timeout(800)
        page.click("#hb-auc-tabs [data-t=track]"); page.wait_for_timeout(1500)
        check(page, f"{label} tracker: feed-error banner keeps last good data",
              "/could not be read/.test(document.querySelector('.lt-warn')?.textContent||'') && document.querySelectorAll('.lt-ticker .lt-sale').length>=10")
        page.locator("#hb-track .hb-hero").screenshot(path=f"{OUT}/{label}-tracker-hero.png")
        page.locator(".lt-warn").first.screenshot(path=f"{OUT}/{label}-tracker-error.png")
        page.unroute("**/data/auction/live-2027.json*")
        page.click("#hb-auc-tabs [data-t=live]"); page.wait_for_timeout(1200)
        check(page, f"{label} auction: data refreshed stamp", STAMP)
        check(page, f"{label} auction: only our own images", NO_IMG)
        page.evaluate("showView('history')"); page.wait_for_timeout(1500)
        check(page, f"{label} history seasons=19", "document.querySelectorAll('.hb-season').length===19")
        check(page, f"{label} history: data refreshed stamp", STAMP)
        check(page, f"{label} history: only our own images", NO_IMG)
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
        avatars = 0
        for v in ("matches", "stats", "teams"):
            page.evaluate(f"showView('{v}')"); page.wait_for_timeout(700)
            page.screenshot(path=f"{OUT}/{label}-{v}.png")
            check(page, f"{label} {v}: data refreshed stamp", STAMP)
            check(page, f"{label} {v}: only our own images", NO_IMG)
            avatars += page.evaluate("Array.from(document.querySelectorAll('img.pimg')).filter(i=>i.complete&&i.naturalWidth>0).length")
        report["checks"].append({"name": f"{label} player avatars drawn", "ok": avatars > 0, "value": avatars})
        # close-ups of the badges and avatars, to judge them at phone size
        page.evaluate("showView('home')"); page.wait_for_timeout(700)
        st = page.locator(".st-row").nth(1)
        if st.count(): st.screenshot(path=f"{OUT}/{label}-badge-standings.png")
        page.evaluate("showView('teams')"); page.wait_for_timeout(700)
        tc = page.locator(".team-card").first
        if tc.count(): tc.screenshot(path=f"{OUT}/{label}-badge-teamcard.png")
        page.evaluate("showView('stats')"); page.wait_for_timeout(700)
        page.locator("#stats-content").screenshot(path=f"{OUT}/{label}-avatars-stats.png")
        ctx.close()
    b.close()

report["optionalMissing"] = sorted(set(report["optionalMissing"]))
failed = report["errors"] or report["missing"] or not all(c["ok"] for c in report["checks"])
json.dump(report, open(f"{OUT}/report.json", "w"), indent=1)
print(json.dumps(report, indent=1))
print("RENDER CHECK FAILED" if failed else "Render check passed")
sys.exit(1 if failed else 0)
