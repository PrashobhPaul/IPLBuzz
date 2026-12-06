#!/usr/bin/env python3
"""Add the official IPL 2027 final auction list to data/auction/2027.json (key "finalList").

Source: the BCCI media advisory of 3 Dec 2026 ("TATA IPL 2027 Player Auction List
Announced") and the auction list PDF it links. The PDF is downloaded and parsed here;
the parsed list is accepted ONLY if it reconciles with every count the advisory prints
(282 players, 208 Indian / 74 overseas, capped/uncapped split, players at each reserve
price). A failed check stops the build and nothing is written.

If the PDF cannot be downloaded (iplt20.com down, or a sandbox without access) the list
already in 2027.json is kept as it is, so the daily build does not lose it.
"""
import io, json, os, re, sys, urllib.request
from collections import Counter

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "data", "auction", "2027.json")
PDF = ("https://www.iplt20.com/cms/files/jot2qw8s50z1/1C2rzkzPKzoAooxX6DUxJ2/"
       "98f575a1549feb25c4834476e1cfd4cb/TATA_IPL_2027_Auction_List_3rd_December.pdf")
ADVISORY = "https://www.iplt20.com/news/article/tata-ipl-2027-player-auction-list-announced"
DATE = "2026-12-03"
# Counts printed in the 3 Dec 2026 advisory.
OFFICIAL = {
    "total": 282, "indian": 208, "overseas": 74,
    "cappedIndian": 12, "cappedOverseas": 64, "uncappedIndian": 196, "uncappedOverseas": 10,
    "reserve": {200: 25, 150: 7, 125: 2, 100: 16, 75: 26, 50: 6, 40: 4, 30: 196},
}
ROLE = {"BATTER": "bat", "BOWLER": "bowl", "ALL-ROUNDER": "ar", "WICKETKEEPER": "wk"}


def download():
    cache = os.environ.get("FINAL_LIST_PDF")
    if cache and os.path.exists(cache):
        return open(cache, "rb").read()
    req = urllib.request.Request(PDF, headers={"User-Agent": "Mozilla/5.0 (IPLBuzz data builder)"})
    return urllib.request.urlopen(req, timeout=120).read()


def cell(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def parse(raw):
    import pdfplumber
    rows, cols = [], None
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for page in pdf.pages:
            for tbl in page.extract_tables():
                for r in tbl:
                    r = [cell(c) for c in r]
                    low = [c.lower() for c in r]
                    if any("first name" in c for c in low):
                        cols = {}
                        for i, c in enumerate(low):
                            for key, pat in (("sr", r"sr"), ("set", r"^set no"), ("setCode", r"2027 set"),
                                             ("first", r"first name"), ("last", r"^surname"), ("country", r"country"),
                                             ("state", r"state"), ("age", r"^age"), ("role", r"specialism"),
                                             ("bat", r"^bat"), ("bowl", r"^bowl"), ("team", r"2026 team|ipl 2026 team"),
                                             ("cua", r"c/u/a"), ("reserve", r"reserve|price")):
                                if key not in cols and re.search(pat, c):
                                    cols[key] = i
                        continue
                    if cols and r and re.fullmatch(r"\d+", r[cols.get("sr", 0)] or ""):
                        rows.append({k: r[i] if i < len(r) else "" for k, i in cols.items()})
    if not rows:
        raise SystemExit("final list: no table rows parsed from the PDF")
    print("final list: columns", cols)
    for r in rows[:3]:
        print("  sample row", r)
    out = []
    for r in rows:
        country = r.get("country", "")
        cua = r.get("cua", "").title()
        role = ROLE.get(r.get("role", "").upper().replace(" ", ""), ROLE.get(r.get("role", "").upper()))
        name = cell(f"{r.get('first', '')} {r.get('last', '')}")
        out.append({
            "sr": int(r["sr"]), "set": int(r["set"]) if r.get("set", "").isdigit() else None,
            "setCode": r.get("setCode") or None, "name": name, "country": country,
            "overseas": country.lower() != "india", "role": role, "specialism": r.get("role") or None,
            "age": int(r["age"]) if r.get("age", "").isdigit() else None,
            "ipl2026": r.get("team") or None, "status": cua or None,
            "base": round(int(re.sub(r"\D", "", r.get("reserve", "")) or 0) / 100, 2),
        })
    return out


def reconcile(L):
    got = {
        "total": len(L), "indian": sum(not p["overseas"] for p in L), "overseas": sum(p["overseas"] for p in L),
        "cappedIndian": sum(p["status"] == "Capped" and not p["overseas"] for p in L),
        "cappedOverseas": sum(p["status"] == "Capped" and p["overseas"] for p in L),
        "uncappedIndian": sum(p["status"] != "Capped" and not p["overseas"] for p in L),
        "uncappedOverseas": sum(p["status"] != "Capped" and p["overseas"] for p in L),
        "reserve": dict(Counter(int(round(p["base"] * 100)) for p in L)),
    }
    bad = [f"{k}: official {v}, parsed {got[k]}" for k, v in OFFICIAL.items() if got[k] != v]
    if [p["sr"] for p in L] != list(range(1, len(L) + 1)):
        bad.append("serial numbers are not 1..N in order")
    if any(not p["role"] for p in L):
        bad.append(f"unknown specialism: {sorted({p['specialism'] for p in L if not p['role']})}")
    if any(not p["name"] or p["base"] <= 0 for p in L):
        bad.append("a row is missing its name or reserve price")
    if bad:
        raise SystemExit("final list does not reconcile with the 3 Dec advisory:\n  " + "\n  ".join(bad))


def main():
    A = json.load(open(OUT))
    try:
        raw = download()
    except Exception as e:  # network: keep what we have
        print(f"final list: PDF not reachable ({e}); keeping the list already in 2027.json"
              if A.get("finalList") else f"final list: PDF not reachable ({e}); no final list yet")
        return
    L = parse(raw)
    reconcile(L)
    A["finalList"] = {
        "date": DATE, "source": "IPL media advisory, 3 Dec 2026, and the auction list PDF",
        "url": ADVISORY, "pdf": PDF, "count": len(L),
        "note": "Reconciled with the advisory's counts: total, Indian/overseas, capped/uncapped and players at each reserve price.",
        "players": L,
    }
    json.dump(A, open(OUT, "w"), ensure_ascii=False, indent=1)
    open(OUT, "a").write("\n")
    print(f"final list: {len(L)} players reconciled; {sum(p['overseas'] for p in L)} overseas")


if __name__ == "__main__":
    main()
