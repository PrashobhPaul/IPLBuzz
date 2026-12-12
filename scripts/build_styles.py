#!/usr/bin/env python3
"""Batting hand and bowling type (pace or spin) for every player the auction Shorts talk about
-> data/history/styles.json

Cricsheet does not record how a player bats or bowls, and the Shorts need it ("a left-handed
bat", "a spinner"). This job reads it from the infobox of each player's English Wikipedia
article, found without guessing names:

  1. Cricsheet's own register of the IPL matches maps each player name to a Cricsheet id;
     Cricsheet's people register maps that id to the player's ESPNcricinfo id.
  2. Wikidata maps the ESPNcricinfo id (property P2697) to the Wikipedia article.
  3. The article's infobox gives "batting" (Right-handed / Left-handed) and "bowling"
     (for example "Right-arm fast-medium" or "Slow left-arm orthodox").

Players on the official auction list with no IPL match in Cricsheet have no id to start from:
their pace or spin comes from the official list's set code (FA, UF = fast bowlers; SP, US =
spinners) and their batting hand stays unknown. Where the list's set code and Wikipedia
disagree for a bowler, the official list wins and the clash is logged.

Each entry records the Wikipedia revision it was read from. Runs in GitHub Actions with the
history data; CRICSHEET_ZIP may point to a local copy of ipl_json.zip.
"""
import csv, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, zipfile

ROOT = os.path.join(os.path.dirname(__file__), "..")
UA = "OverlytixBot/1.0 (https://prashobhpaul.github.io/OverlytiX/; data job)"
ZIP_URL = "https://cricsheet.org/downloads/ipl_json.zip"
PEOPLE_URL = "https://cricsheet.org/register/people.csv"
OUT = os.path.join(ROOT, "data", "history", "styles.json")

SPIN = ("off break", "off-break", "offbreak", "off spin", "off-spin", "leg break", "leg-break", "legbreak", "leg spin",
        "leg-spin", "orthodox", "googly", "chinaman", "wrist", "unorthodox", "slow left")
PACE = ("fast", "medium")


def fetch(url, data=None, tries=7):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": "application/json, text/csv, */*"})
            return urllib.request.urlopen(req, timeout=60).read()
        except urllib.error.HTTPError as e:                     # rate limits: wait as long as asked, else back off
            if k == tries - 1 or e.code not in (429, 500, 502, 503, 504):
                raise
            wait = e.headers.get("Retry-After")
            time.sleep(int(wait) if wait and wait.isdigit() else 10 * 2 ** k)
        except OSError:
            if k == tries - 1:
                raise
            time.sleep(5 * (k + 1))


def load(p):
    return json.load(open(os.path.join(ROOT, p)))


def bowl_kind(text):
    """'pace', 'spin' or None from an infobox bowling line. The first style named is the main one."""
    t = (text or "").lower()
    hits = [(t.find(w), "spin") for w in SPIN if w in t] + [(t.find(w), "pace") for w in PACE if w in t]
    return min(hits)[1] if hits else None


def bat_hand(text):
    t = (text or "").lower()
    return "L" if "left" in t else "R" if "right" in t else None


def infobox(wikitext):
    """The batting and bowling lines of an {{Infobox cricketer}}, links and refs removed."""
    out = {}
    for key in ("batting", "bowling"):
        m = re.search(r"^\s*\|\s*" + key + r"\s*=\s*(.*)$", wikitext, flags=re.M | re.I)
        if m:
            v = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>|<!--.*?-->", "", m.group(1))
            v = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", v)
            v = re.sub(r"\{\{[^}]*\}\}", "", v).strip(" '")
            out[key] = v
    return out


def wanted_names():
    """Display names of every player in a 2027 squad, released or traded, or on the official auction list."""
    a = load("data/auction/2027.json")
    names = set()
    for t in a["teams"].values():
        names |= {r["name"] for r in t["retained"]} | {r["name"] for r in t["released"]}
    names |= {p["name"] for p in a["finalList"]["players"]}
    return a, names


def main():
    a, names = wanted_names()
    sets = {p["name"]: p.get("setCode", "") for p in a["finalList"]["players"]}
    to_cs = {v: k for k, v in load("data/names.json")["cricsheet"].items()}
    to_cs.update(a.get("cricsheetNames", {}))
    raw = open(os.environ["CRICSHEET_ZIP"], "rb").read() if os.environ.get("CRICSHEET_ZIP") else fetch(ZIP_URL)
    z = zipfile.ZipFile(io.BytesIO(raw))
    reg, teams_of = {}, {}                                      # Cricsheet name -> id, as the IPL matches record it
    for n in z.namelist():
        if n.endswith(".json"):
            d = json.loads(z.read(n))
            reg.update(d["info"].get("registry", {}).get("people", {}))
    people = {r["identifier"]: r for r in csv.DictReader(io.StringIO(fetch(PEOPLE_URL).decode("utf-8")))}

    claimed = {v for k, v in to_cs.items()}                     # short names that already belong to a known full name

    def cs_name(name):
        if to_cs.get(name) in reg:
            return to_cs[name]
        if name in reg:
            return name
        w = name.split()                                        # "Hardik Pandya" -> the one "H... Pandya" in the IPL register,
        hits = [k for k in reg if k.split()[-1] == w[-1] and k.split()[0][0] == w[0][0] and k not in claimed]
        return hits[0] if len(hits) == 1 else None              # never one claimed by someone else ("SA Yadav")

    rows, cid_of = {}, {}
    for name in sorted(names):
        cs = cs_name(name)
        cid = people.get(reg.get(cs, ""), {}).get("key_cricinfo") if cs else None
        rows[name] = {"cricsheet": cs}
        if cid:
            cid_of[name] = cid

    title_of = {}                                               # ESPNcricinfo id -> Wikipedia title, 200 ids a query
    ids = sorted(set(cid_of.values()))
    for k in range(0, len(ids), 200):
        q = ("SELECT ?cid ?article WHERE { VALUES ?cid { %s } ?item wdt:P2697 ?cid . ?article schema:about ?item ; "
             "schema:isPartOf <https://en.wikipedia.org/> . }") % " ".join('"%s"' % c for c in ids[k:k + 200])
        res = json.loads(fetch("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q, "format": "json"})))
        for b in res["results"]["bindings"]:
            title_of[b["cid"]["value"]] = urllib.parse.unquote(b["article"]["value"].rsplit("/", 1)[1]).replace("_", " ")
        time.sleep(1)

    text_of = {}                                                # Wikipedia title -> (wikitext, revision id), 50 a query
    titles = sorted(set(title_of.values()))
    for k in range(0, len(titles), 20):
        q = {"action": "query", "prop": "revisions", "rvprop": "content|ids", "rvslots": "main", "format": "json",
             "formatversion": "2", "maxlag": "5", "titles": "|".join(titles[k:k + 20])}
        res = json.loads(fetch("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(q)))
        for p in res["query"]["pages"]:
            if p.get("revisions"):
                r = p["revisions"][0]
                text_of[p["title"]] = (r["slots"]["main"]["content"], r["revid"])
        time.sleep(4)

    clashes, out = [], {}
    for name, row in rows.items():
        title = title_of.get(cid_of.get(name, ""))
        box = infobox(text_of[title][0]) if title in text_of else {}
        e = {}
        if box.get("batting"):
            e["bat"] = bat_hand(box["batting"])
        if box.get("bowling"):
            e["bowlRaw"] = box["bowling"]
            e["bowl"] = bowl_kind(box["bowling"])
        code = sets.get(name, "")
        listed = "pace" if code[:2] in ("FA", "UF") else "spin" if code[:2] in ("SP", "US") else None
        if listed:
            if e.get("bowl") and e["bowl"] != listed:
                clashes.append(f"{name}: Wikipedia '{e.get('bowlRaw')}', auction set {code}")
            e["bowl"], e["bowlFrom"] = listed, f"official auction list, set {code}"
        if title in text_of:
            e["wiki"], e["revid"] = title, text_of[title][1]
        if e:
            out[name] = e
    doc = {"source": "English Wikipedia infoboxes (CC BY-SA), found through Cricsheet's people register and Wikidata "
                     "(ESPNcricinfo id, P2697); bowlers on the official IPL 2027 auction list take pace or spin from its set code",
           "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "counts": {"players": len(rows), "withHand": sum(1 for e in out.values() if e.get("bat")),
                      "withBowl": sum(1 for e in out.values() if e.get("bowl"))},
           "clashes": clashes, "players": dict(sorted(out.items()))}
    json.dump(doc, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(doc["counts"]), f"{len(clashes)} clashes")
    for c in clashes:
        print("  clash:", c)


if __name__ == "__main__":
    main()
