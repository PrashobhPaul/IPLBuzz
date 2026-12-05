"""One-off probe: shapes of the Wikipedia auction/retention tables for 2025 and 2026."""
import io, json, urllib.request, urllib.parse
import pandas as pd
out = {}
for yr in (2025, 2026):
    page = f"List_of_{yr}_Indian_Premier_League_personnel_changes"
    u = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({"action": "parse", "page": page, "prop": "text|revid", "format": "json", "formatversion": 2})
    j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "IPLBuzz-data-builder (github.com/PrashobhPaul/IPLBuzz)"}), timeout=120).read())
    html = j["parse"]["text"]; out[f"{yr}_revid"] = j["parse"].get("revid")
    open(f"scripts/probe/wiki_{yr}.html", "w").write(html)
    tabs = pd.read_html(io.StringIO(html))
    out[yr] = [{"i": i, "shape": list(t.shape), "cols": [str(c) for c in t.columns][:14], "head": t.head(3).astype(str).values.tolist()} for i, t in enumerate(tabs)]
json.dump(out, open("scripts/probe/wiki_probe_out.json", "w"), indent=1, default=str)
print("ok", {k: len(v) for k, v in out.items() if isinstance(v, list)})
