"""Search NASA Image and Video Library (public domain) for Arctic videos."""
import json, sys, time, urllib.parse, urllib.request
UA = "ArcticDocBuilder/1.0"
def get(url):
    for a in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return json.load(r)
        except Exception as e:
            err = e; time.sleep(3 + 4 * a)
    print("FAIL", url, err, file=sys.stderr); return {}
out = {}
for q in sys.argv[2:]:
    d = get("https://images-api.nasa.gov/search?" + urllib.parse.urlencode({"q": q, "media_type": "video"}))
    for it in d.get("collection", {}).get("items", []):
        m = it["data"][0]
        nid = m["nasa_id"]
        if nid in out: continue
        out[nid] = {"nasa_id": nid, "title": m.get("title"), "desc": (m.get("description") or "")[:400],
                    "date": m.get("date_created"), "center": m.get("center"), "q": q,
                    "thumb": next((l["href"] for l in it.get("links", []) if l.get("render") == "image"), None)}
    time.sleep(0.3)
json.dump(out, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
print(len(out), "videos")
