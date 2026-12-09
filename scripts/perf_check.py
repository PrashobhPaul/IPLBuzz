#!/usr/bin/env python3
"""How fast does Overlytix become usable on a bad connection?

Opens the app in a phone-sized browser against scripts/slow_server.py and reports, in seconds:
  first    something of ours is on screen (the brand mark drawn in code)
  logo     the loading screen's logo artwork is on screen
  app      the header and placeholders (or content) have replaced the loading screen
  content  Home shows real data
for a first visit (nothing cached) and a repeat visit (service worker and caches warm).

    python scripts/perf_check.py            # prints a table, writes _perf/report.json
    python scripts/perf_check.py --budget   # also fails if a repeat visit is slower than the budget

The app loads nothing from other hosts, so nothing else needs to be reachable.
"""
import argparse, json, os, sys, threading
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slow_server

PROFILES = [("3G, 400 kbps", 400, 400), ("2G, 100 kbps", 100, 600)]
BUDGET = {"first": 1.0, "app": 1.5, "content": 2.5}     # repeat visit, any profile
CHROME = os.environ.get("CHROME_PATH")

WATCH = """
(() => { const t = window.__t = {}; const mark = (k) => { if (!(k in t)) t[k] = performance.now(); };
  const tick = () => {
    const logo = document.querySelector('#splash .sp-logo');
    if (logo && logo.complete && logo.naturalWidth > 0) mark('logo');
    const splash = document.getElementById('splash');
    if (document.querySelector('nav') && (!splash || splash.classList.contains('out'))) { mark('app'); if (!t.logo) mark('logo'); }
    const fp = performance.getEntriesByType('paint').find((e) => e.name === 'first-contentful-paint');
    if (fp && !('first' in t)) t.first = fp.startTime;
    if (document.body && !document.body.classList.contains('booting') && document.querySelector('#home-content > *:not(.ld)')) mark('content');
    if (!t.content || !('first' in t)) requestAnimationFrame(tick);
  }; requestAnimationFrame(tick); })();
"""


def visit(ctx, url, timeout_s):
    page = ctx.new_page()
    page.add_init_script(WATCH)
    page.goto(url, wait_until="commit", timeout=timeout_s * 1000)
    try:
        page.wait_for_function("window.__t && window.__t.content", timeout=timeout_s * 1000)
    except Exception:
        pass
    t = page.evaluate("window.__t || {}")
    try:                                 # a reader stays on the page; let the service worker finish storing it
        page.evaluate("navigator.serviceWorker ? Promise.race([navigator.serviceWorker.ready, new Promise(r => setTimeout(r, 90000))]) : null")
    except Exception:
        pass
    page.wait_for_timeout(4000)
    page.close()
    return {k: (round(t[k] / 1000, 2) if k in t else None) for k in ("first", "logo", "app", "content")}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--budget", action="store_true"); a = ap.parse_args()
    out, failed = [], []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]) if CHROME else p.chromium.launch()
        for i, (name, kbps, lat) in enumerate(PROFILES):
            port = 8010 + i
            srv = slow_server.serve(port, kbps, lat)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{port}/"
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            first = visit(ctx, url, 240)
            warm = visit(ctx, url, 240)        # lets a freshly installed worker take control
            repeat = visit(ctx, url, 240)
            ctx.close(); srv.shutdown()
            out.append({"profile": name, "first": first, "repeat": repeat})
            for k, limit in BUDGET.items():
                if repeat[k] is None or repeat[k] > limit:
                    failed.append(f"{name}: repeat visit '{k}' took {repeat[k]}s (budget {limit}s)")
        b.close()
    os.makedirs("_perf", exist_ok=True)
    json.dump({"budget": BUDGET, "results": out, "failed": failed}, open("_perf/report.json", "w"), indent=1)
    print(f"{'connection':<16}{'visit':<8}{'first':>7}{'logo':>7}{'app':>7}{'content':>9}")
    for r in out:
        for v in ("first", "repeat"):
            m = r[v]; print(f"{r['profile']:<16}{v:<8}{str(m['first']):>7}{str(m['logo']):>7}{str(m['app']):>7}{str(m['content']):>9}")
    if a.budget and failed:
        print("\n".join(failed)); sys.exit(1)


if __name__ == "__main__":
    main()
