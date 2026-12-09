#!/usr/bin/env python3
"""Store graphics for Google Play, made from the app itself and the logo.

Writes docs/play-store/graphics/: icon-512.png, feature-1024x500.png and six 1080 x 1920 phone screenshots (JPEG).
Rerun after a visible change to the app.

    python scripts/brand/make_play_graphics.py
Needs: playwright (chromium).
"""
import functools, http.server, os, shutil, threading
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "docs", "play-store", "graphics")
CHROME = os.environ.get("CHROME_PATH")

FEATURE = """<!doctype html><meta charset="utf-8"><style>
@font-face{font-family:Teko;src:url(/fonts/teko-var-latin.woff2) format('woff2');font-weight:500 700}
@font-face{font-family:'DM Sans';src:url(/fonts/dm-sans-var-latin.woff2) format('woff2');font-weight:400 500}
*{margin:0}body{width:1024px;height:500px;overflow:hidden;display:flex;align-items:center;gap:44px;padding:0 70px;box-sizing:border-box;color:#eef2fc;
 background:radial-gradient(90% 120% at 88% 10%,rgba(30,143,255,.42),transparent 60%),radial-gradient(70% 90% at 0% 100%,rgba(255,122,26,.18),transparent 60%),linear-gradient(120deg,#06173f,#010c2c 55%,#00061a)}
img{width:250px;height:250px;border-radius:56px;box-shadow:0 24px 60px rgba(0,0,0,.5)}
h1{font:700 128px/.9 Teko,sans-serif;letter-spacing:5px}h1 i{font-style:normal;color:#ffb21f}
p{font:500 34px/1.25 'DM Sans',sans-serif;color:#c9d3ea;margin-top:10px}
small{display:block;font:500 25px/1.3 'DM Sans',sans-serif;color:#8fa3cc;margin-top:18px}
</style><img src="/logo.png" alt=""><div><h1>OVERLY<i>TIX</i></h1><p>Cricket analytics</p><small>Auction value grades, match insights, news and records</small></div>"""

SHOTS = [("1-home", "showView('home')", 0), ("2-auction", "showView('auction')", 0), ("3-report-cards", "(window.Hub&&Hub.auctionTab('report'),showView('auction'))", 0),
         ("4-match", "showView('matches')", 1), ("5-news", "showView('news')", 0), ("6-history", "showView('history')", 0)]


def main():
    os.makedirs(OUT, exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "logo.png"), os.path.join(OUT, "icon-512.png"))

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]) if CHROME else p.chromium.launch()
        page = b.new_page(viewport={"width": 1024, "height": 500})
        page.goto(base + "/privacy.html"); page.set_content(FEATURE, wait_until="networkidle")
        page.evaluate("document.fonts.ready"); page.screenshot(path=os.path.join(OUT, "feature-1024x500.png")); page.close()
        ctx = b.new_context(viewport={"width": 360, "height": 640}, device_scale_factor=3, service_workers="block")
        page = ctx.new_page()
        page.goto(base + "/", wait_until="networkidle"); page.wait_for_timeout(1500)
        page.add_style_tag(content="#chat-fab{display:none!important}")
        for name, js, open_match in SHOTS:
            page.evaluate(js); page.wait_for_timeout(1200)
            if open_match:
                page.locator("#view-matches .mc-card").first.click(); page.wait_for_timeout(1200)
            page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(OUT, f"phone-{name}.jpg"), type="jpeg", quality=90)
            print("phone-" + name)
        b.close()
    srv.shutdown()


if __name__ == "__main__":
    main()
