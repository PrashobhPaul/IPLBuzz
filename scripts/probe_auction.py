#!/usr/bin/env python3
"""TEMPORARY probe (removed before merge): load iplt20.com auction pages in
headless Chromium and record every XHR/fetch request and JSON response, so the
live poller can target the official data source."""
import json, os, re
from playwright.sync_api import sync_playwright

OUT = "_probe"; os.makedirs(OUT, exist_ok=True)
PAGES = ["https://www.iplt20.com/auction/2026", "https://www.iplt20.com/auction/2026/unsold",
         "https://www.iplt20.com/auction/2026/teams?team=KKR", "https://www.iplt20.com/auction/2027",
         "https://www.iplt20.com/auction/2027/to-be-auctioned"]
log = []
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36")
    for i, url in enumerate(PAGES):
        page = ctx.new_page(); reqs = []
        def on_resp(r, reqs=reqs, i=i):
            rt = r.request.resource_type
            if rt not in ("xhr", "fetch", "script", "document"):
                return
            entry = {"url": r.url, "type": rt, "status": r.status, "ct": r.headers.get("content-type", "")}
            try:
                body = r.body()
                entry["len"] = len(body)
                if rt in ("xhr", "fetch", "document") or "json" in entry["ct"]:
                    fn = f"{OUT}/p{i}-r{len(reqs)}.txt"
                    open(fn, "wb").write(body[:2_000_000]); entry["saved"] = fn
                elif rt == "script":
                    txt = body.decode("utf-8", "replace")
                    hits = sorted(set(re.findall(r"[\"'`](https?://[^\"'`\s]{6,200}|/api/[^\"'`\s]{2,200}|[^\"'`\s]*(?:auction|feed|amazonaws)[^\"'`\s]{0,160})[\"'`]", txt, re.I)))
                    hits = [h for h in hits if re.search(r"auction|feed|api|amazonaws|json|sold", h, re.I)]
                    if hits: entry["hits"] = hits[:120]
            except Exception as e:
                entry["err"] = str(e)
            reqs.append(entry)
        page.on("response", on_resp)
        try:
            page.goto(url, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(5000)
            open(f"{OUT}/p{i}-dom.html", "w").write(page.content())
            open(f"{OUT}/p{i}-text.txt", "w").write(page.inner_text("body"))
            page.screenshot(path=f"{OUT}/p{i}.png", full_page=False)
        except Exception as e:
            reqs.append({"error": str(e)})
        log.append({"page": url, "requests": reqs})
        page.close()
json.dump(log, open(f"{OUT}/network.json", "w"), indent=1)
