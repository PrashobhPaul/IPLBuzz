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
        STAMP = "/^Updated .+ IST(just now|\\d+ (min|hours?|days?) ago)$/.test(document.getElementById('data-stamp')?.textContent||'') && !document.getElementById('data-stamp').hidden"
        check(page, f"{label} home: data refreshed stamp", STAMP)
        # Home shows the newest data the app holds: the later of the season build and the news read
        check(page, f"{label} home: stamp shows the newest data time", "(function(){var a=Date.parse(CONFIG.dataBuiltAt||0),b=Date.parse((window.News&&News.builtAt())||0),t=fmtIST(new Date(Math.max(a,b)).toISOString());return (document.getElementById('data-stamp').textContent||'').indexOf(t)===8})()")
        check(page, f"{label} footer disclaimer", "/not affiliated with.*BCCI/.test(document.querySelector('.site-foot')?.textContent||'')")
        NO_IMG = "Array.from(document.images).every(i=>i.src.startsWith('data:image/svg+xml')||/\\/logo(-192)?\\.png$/.test(i.src)||/\\/logo-nav\\.webp$/.test(i.src)||/\\/videos\\/posters\\/[\\w-]+\\.webp$/.test(i.src)||/\\/logo-splash\\.webp$/.test(i.src)||/\\/logos\\/[a-z]{2,4}\\.webp$/.test(i.src))"
        check(page, f"{label} loading screen: gone once the app is ready", "!document.getElementById('splash') && !document.body.classList.contains('booting')")
        check(page, f"{label} loading: no placeholder left on home", "!document.querySelector('#home-content .ld')")
        check(page, f"{label} home: only our own images", NO_IMG)
        # News: strip on home, then the full view with its tabs, team filter and publisher links
        check(page, f"{label} home: news strip shows stories", "document.querySelectorAll('.nw-home .nw-item').length>0 && document.querySelectorAll('.nw-home .nw-item').length<=4")
        page.locator(".nw-home").screenshot(path=f"{OUT}/{label}-news-home.png")
        page.evaluate("showView('news')"); page.wait_for_timeout(900)
        page.screenshot(path=f"{OUT}/{label}-news.png", full_page=False)
        check(page, f"{label} news: stories listed", "document.querySelectorAll('#news-content .nw-item, #news-content .nw-lead').length>0")
        check(page, f"{label} news: every publisher is on the trusted list", "Promise.all([fetch('./data/news.json').then(r=>r.json()), fetch('./data/news-sources.json').then(r=>r.json())]).then(d=>d[0].stories.length>0 && d[0].stories.every(s=>s.sources.every(x=>d[1].sites.some(t=>x.site===t||x.site.endsWith('.'+t)))))")
        check(page, f"{label} news: every headline links out to a publisher", "Array.from(document.querySelectorAll('#news-content .nw-h a')).every(a=>/^https?:/.test(a.href) && a.target==='_blank' && /noopener/.test(a.rel))")
        check(page, f"{label} news: every story carries a label", "Array.from(document.querySelectorAll('#news-content .nw-item, #news-content .nw-lead')).every(a=>a.querySelector('.nw-st').textContent.trim().length>0)")
        check(page, f"{label} news: latest tab leaves analysis out", "!document.querySelector('#nw-body .nw-analysis')")
        check(page, f"{label} news: stamp says when news was checked", "/News checked/.test(document.getElementById('data-stamp').textContent)")
        more = page.locator("#news-content .nw-more").first
        if more.count():
            more.click(); page.wait_for_timeout(200)
            check(page, f"{label} news: other publishers open on tap", "document.querySelector('#news-content .nw-src:not([hidden]) li a')!==null")
        # A quiet day on the trusted publishers can have no unconfirmed story, or none for a team: test the tab and the filter when they are there.
        if page.locator("#news-content .nw-tab[data-tab=unconfirmed]").count():
            page.click("#news-content .nw-tab[data-tab=unconfirmed]"); page.wait_for_timeout(300)
            check(page, f"{label} news: unconfirmed tab shows only unconfirmed", "Array.from(document.querySelectorAll('#nw-body .nw-item, #nw-body .nw-lead')).every(a=>a.classList.contains('nw-unconfirmed'))")
            page.screenshot(path=f"{OUT}/{label}-news-unconfirmed.png", full_page=False)
        page.click("#news-content .nw-tab[data-tab=latest]"); page.wait_for_timeout(200)
        if page.locator("#news-content .nw-team[data-team=PBKS]").count():
            page.click("#news-content .nw-team[data-team=PBKS]"); page.wait_for_timeout(300)
        check(page, f"{label} news: team filter keeps only that team", "Array.from(document.querySelectorAll('#nw-body .nw-item, #nw-body .nw-lead')).every(a=>a.querySelector('.nw-tm img[alt=\"Punjab Kings\"]'))")
        page.click("#news-content .nw-team[data-team='']"); page.wait_for_timeout(200)
        check(page, f"{label} news: only our own images", NO_IMG)
        page.evaluate("showView('home')"); page.wait_for_timeout(500)
        # Back button: Home, then one section, then one match; Back walks out the same way
        check(page, f"{label} back: at Home again after the Home button", "history.state && history.state.v==='home' && history.state.d===0")
        page.evaluate("showView('stats')"); page.wait_for_timeout(300)
        page.evaluate("showView('matches')"); page.wait_for_timeout(300)
        check(page, f"{label} back: switching sections does not pile up history", "history.state.v==='matches' && history.state.d===1")
        page.locator("#view-matches .mc-card").first.click(); page.wait_for_timeout(600)
        check(page, f"{label} back: a match is one step deeper", "document.getElementById('view-match-detail').classList.contains('on') && history.state.d===2")
        page.go_back(); page.wait_for_timeout(500)
        check(page, f"{label} back: Back from a match returns to Matches", "document.getElementById('view-matches').classList.contains('on')")
        page.go_back(); page.wait_for_timeout(500)
        check(page, f"{label} back: Back from a section returns Home", "document.getElementById('view-home').classList.contains('on') && history.state.d===0")
        page.go_forward(); page.wait_for_timeout(400); page.go_forward(); page.wait_for_timeout(600)
        check(page, f"{label} back: Forward reopens the same match", "document.getElementById('view-match-detail').classList.contains('on') && document.getElementById('match-detail-content').textContent.trim().length>200")
        page.click("#match-back-btn"); page.wait_for_timeout(500)
        check(page, f"{label} back: the in-page Back button steps back, not forward", "document.getElementById('view-matches').classList.contains('on') && history.state.d===1")
        page.evaluate("showView('home')"); page.wait_for_timeout(500)
        check(page, f"{label} back: Home button unwinds to the first entry", "document.getElementById('view-home').classList.contains('on') && history.state.d===0")
        # Phone layout: bottom tab bar and the More sheet; desktop keeps the top navigation
        if label == "phone":
            check(page, "phone tabs: bar shown, top buttons hidden", "getComputedStyle(document.getElementById('tabbar')).display==='grid' && getComputedStyle(document.querySelector('nav .nav-btns')).display==='none'")
            page.click("#tab-news"); page.wait_for_timeout(400)
            check(page, "phone tabs: News tab opens News and lights up", "document.getElementById('view-news').classList.contains('on') && document.getElementById('tab-news').classList.contains('on')")
            page.click("#tab-more"); page.wait_for_timeout(300)
            check(page, "phone tabs: More opens the sheet", "document.body.classList.contains('more-open') && getComputedStyle(document.getElementById('more-sheet')).display==='block'")
            page.screenshot(path=f"{OUT}/phone-more-sheet.png")
            page.click("#more-sheet button:nth-of-type(1)"); page.wait_for_timeout(400)
            check(page, "phone tabs: Stats opens from the sheet, sheet closes, More stays lit", "document.getElementById('view-stats').classList.contains('on') && !document.body.classList.contains('more-open') && document.getElementById('tab-more').classList.contains('on')")
            check(page, "phone tabs: Videos entry hidden while there are no videos", "getComputedStyle(document.querySelector('#more-sheet .vd-more')).display==='none'")
            page.click("#tab-home"); page.wait_for_timeout(500)
            check(page, "phone tabs: chat button sits above the bar", "document.getElementById('chat-fab').getBoundingClientRect().bottom <= document.getElementById('tabbar').getBoundingClientRect().top")
            page.screenshot(path=f"{OUT}/phone-home-tabs.png")
        else:
            check(page, "desktop: no tab bar, top navigation shown", "getComputedStyle(document.getElementById('tabbar')).display==='none' && getComputedStyle(document.querySelector('nav .nav-btns')).display!=='none'")
        check(page, f"{label} refresh: the button is on the page", "(function(){var b=document.getElementById('sync-btn');return !!b && b.getBoundingClientRect().width>30 && typeof syncNow==='function'})()")
        check(page, f"{label} fonts: served by the app itself", "Array.from(document.fonts).length>0 && performance.getEntriesByType('resource').every(r=>!/fonts\\.(googleapis|gstatic)\\.com/.test(r.name))")
        check(page, f"{label} footer: Android download offered on the web", "(function(){var a=document.querySelector('.foot-app a');return !!a && /downloads\\/Overlytix\\.apk$/.test(a.getAttribute('href')) && getComputedStyle(a.parentNode).display!=='none'})()")
        # The analyst: answers worked out from the app's data, on the device. No canned replies, no outside calls.
        check(page, f"{label} analyst: not loaded until it is opened", "typeof Analyst==='undefined' && !performance.getEntriesByType('resource').some(r=>/analyst\\.js/.test(r.name))")
        def says(q): return page.evaluate("async q => { await loadAnalyst(); const t = performance.now(); const h = await Analyst.answer(q); return [h, performance.now() - t]; }", q)
        def fact(name, ok): report["checks"].append({"name": f"{label} analyst: {name}", "ok": bool(ok)})
        # A data file that could not be read (offline) is fetched again on the next question, not remembered as missing.
        page.route("**/data/history/*.json*", lambda r: r.abort())
        offline = page.evaluate("async q => { await loadAnalyst(); try { return await Analyst.answer(q); } catch (e) { return 'error ' + e; } }", "who won ipl 2016")
        page.unroute("**/data/history/*.json*")
        fact("a file that failed to load is tried again on the next question", "could not find" in offline and "Sunrisers Hyderabad beat" in says("who won ipl 2016")[0])
        a = says("Sanju")[0]; fact("a first name finds the player and his figures", "Sanju Samson" in a and "Batting:" in a)
        a = says("Which are the major traids that happened this week?")[0]; fact("a misspelt news question gets the trade stories, not a stock line", "Trades" in a and "is complete" not in a)
        a = says("how many runs did kohli score against gt")[0]; fact("player against a team is worked out from the scorecards", "against Gujarat Titans" in a and "runs" in a)
        fact("team purse comes from the auction file", "₹" in says("csk purse")[0])
        fact("an earlier season comes from the history files", "Sunrisers Hyderabad" in says("who won ipl 2016")[0])
        fact("career records are held from 2008", "V Kohli" in says("most runs all time")[0])
        fact("another season's scorecards load on demand", "IPL 2025" in says("virat kohli 2025")[0])
        fact("dismissals are read from the scorecard lines", "Out" in says("how did kohli get out")[0] and "catches" in says("most catches")[0].lower())
        a = says("expert talk csk")[0]; fact("expert talk is credited and marked as discussion", ("In the talk for Chennai Super Kings" in a and "discussed, not recommended" in a) or "No channel we follow" in a)
        a = says("asdfgh qwerty zzz")[0]; fact("nonsense is declined, with suggestions", ("could not find" in a or "no data on" in a) and "data-ask" in a)
        a = says("<img src=x onerror=alert(1)>")[0]; fact("typed markup never comes back as markup", "<img" not in a and "onerror=" not in a.replace("&lt;", ""))
        fact("an answer takes well under a second", says("kohli strike rate")[1] < 300)
        page.click("#chat-fab"); page.wait_for_timeout(500)
        check(page, f"{label} analyst: the window is solid, not see-through", "(function(){var c=getComputedStyle(document.getElementById('chat-panel')).backgroundColor.match(/[\\d.]+/g);return c.length<4||+c[3]===1})()")
        page.fill("#chat-input", "<img src=x onerror=alert(1)> match 34"); page.press("#chat-input", "Enter"); page.wait_for_timeout(900)
        check(page, f"{label} analyst: a typed question is answered in the window, markup stays text", "document.querySelectorAll('#chat-messages .cb-bot').length>=2 && !document.querySelector('#chat-messages img') && /Match 34/.test(document.getElementById('chat-messages').textContent)")
        page.screenshot(path=f"{OUT}/{label}-analyst.png")
        page.click("#chat-messages .cb-go[data-match]"); page.wait_for_timeout(600)
        check(page, f"{label} analyst: the scorecard button opens the match and closes the window", "document.getElementById('view-match-detail').classList.contains('on') && !document.body.classList.contains('chat-open')")
        check(page, f"{label} analyst: nothing was sent to another host", "performance.getEntriesByType('resource').every(r=>new URL(r.name).origin===location.origin)")
        page.evaluate("showView('home')"); page.wait_for_timeout(300)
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

    # Slow connection: season files held back, so the loading screen and then the placeholders are on screen.
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, service_workers="block")
    page = ctx.new_page()
    page.on("pageerror", lambda e: report["errors"].append(f"slow: pageerror {e}"))
    held, released = [], [False]
    page.route("**/*.csv", lambda route: route.continue_() if released[0] else held.append(route))
    script, script_out = [], [False]      # one script held back keeps the loading screen up long enough to look at
    page.route("**/hub.js", lambda route: route.continue_() if script_out[0] else script.append(route))
    page.goto(BASE, wait_until="commit")
    page.wait_for_selector("#splash .sp-logo", timeout=5000)
    check(page, "slow: brand mark is drawn before the logo artwork arrives", "!!document.querySelector('#splash .sp-pre .ld-spin svg') && /OVERLY/.test(document.querySelector('#splash .sp-word').textContent)")
    page.wait_for_function("(function(){var i=document.querySelector('#splash .sp-logo');return i && i.complete && i.naturalWidth>0})()", timeout=8000); page.wait_for_timeout(500)
    check(page, "slow: loading screen shows the logo", "(function(){var i=document.querySelector('#splash .sp-logo');return !!i && i.complete && i.naturalWidth>0 && !document.getElementById('splash').classList.contains('out')})()")
    page.screenshot(path=f"{OUT}/slow-1-loading-screen.png")
    script_out[0] = True
    for r in script: r.continue_()
    page.wait_for_timeout(1500)
    check(page, "slow: placeholders take over from the loading screen", "!!document.querySelector('#home-content .ld .sk') && (!document.getElementById('splash') || document.getElementById('splash').classList.contains('out'))")
    page.screenshot(path=f"{OUT}/slow-2-placeholders.png")
    report["checks"].append({"name": "slow: season files were held back", "ok": len(held) > 0, "value": len(held)})
    released[0] = True
    for r in held: r.continue_()
    page.wait_for_selector("#home-content .hb-home", timeout=30000); page.wait_for_timeout(600)
    check(page, "slow: app takes over from the placeholders", "!document.querySelector('#home-content .ld') && !document.body.classList.contains('booting')")
    ctx.close()
    b.close()

report["optionalMissing"] = sorted(set(report["optionalMissing"]))
failed = report["errors"] or report["missing"] or not all(c["ok"] for c in report["checks"])
json.dump(report, open(f"{OUT}/report.json", "w"), indent=1)
print(json.dumps(report, indent=1))
print("RENDER CHECK FAILED" if failed else "Render check passed")
sys.exit(1 if failed else 0)
