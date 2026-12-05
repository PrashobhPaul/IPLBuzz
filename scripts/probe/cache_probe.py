"""Temporary: cache IPL 2023+ Cricsheet matches and the register names for local development."""
import io, json, urllib.request, zipfile, os
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "IPLBuzz"}), timeout=180).read()
os.makedirs("scripts/probe/cache", exist_ok=True)
z = zipfile.ZipFile(io.BytesIO(get("https://cricsheet.org/downloads/ipl_json.zip")))
out = zipfile.ZipFile("scripts/probe/cache/ipl_2023plus.zip", "w", zipfile.ZIP_DEFLATED)
n = 0
for name in z.namelist():
    if not name.endswith(".json"): continue
    m = json.loads(z.read(name))
    if int(m["info"]["dates"][0][:4]) >= 2023:
        out.writestr(name, z.read(name)); n += 1
out.close()
open("scripts/probe/cache/names.csv", "wb").write(get("https://cricsheet.org/register/names.csv"))
print("cached", n)
