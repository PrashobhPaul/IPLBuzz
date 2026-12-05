"""One-off probe: what does the Cricsheet register give us for full names?"""
import csv, io, urllib.request, json, zipfile
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "IPLBuzz"}), timeout=120).read()
out = {}
people = list(csv.DictReader(io.StringIO(get("https://cricsheet.org/register/people.csv").decode())))
names = list(csv.DictReader(io.StringIO(get("https://cricsheet.org/register/names.csv").decode())))
out["people_cols"] = list(people[0].keys()); out["names_cols"] = list(names[0].keys())
out["people_n"] = len(people); out["names_n"] = len(names)
want = ["V Kohli", "JJ Bumrah", "SA Yadav", "V Suryavanshi", "CV Varun", "RG Sharma", "MS Dhoni", "Rashid Khan", "B Sai Sudharsan", "PWH de Silva"]
byname = {p["name"]: p for p in people}
ids = {w: byname.get(w, {}).get("identifier") for w in want}
out["people_rows"] = {w: byname.get(w) for w in want}
alt = {}
for r in names:
    for w, i in ids.items():
        if i and r.get("identifier") == i:
            alt.setdefault(w, []).append(r.get("name"))
out["alt_names"] = alt
z = zipfile.ZipFile(io.BytesIO(get("https://cricsheet.org/downloads/ipl_json.zip")))
m = json.loads(z.read([n for n in z.namelist() if n.endswith(".json")][-1]))
out["sample_info_keys"] = list(m["info"].keys()); out["sample_event"] = m["info"].get("event")
out["sample_registry"] = list(m["info"]["registry"]["people"].items())[:3]
json.dump(out, open("scripts/probe/names_probe_out.json", "w"), indent=1)
print(json.dumps(out, indent=1)[:3000])
