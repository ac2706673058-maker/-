"""One generator=search call per query returns titles + license metadata together (few API hits)."""
import json, sys, os, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wm
FREE = ("public domain", "pd", "cc0", "cc by", "cc-by", "no restrictions")
def collect(query, limit=50):
    r = wm.api({"action": "query", "generator": "search", "gsrsearch": query, "gsrnamespace": 6, "gsrlimit": limit,
                "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 480,
                "iiextmetadatafilter": "LicenseShortName|Artist|Credit|ImageDescription|DateTimeOriginal"}, min_gap=3)
    out = {}
    for p in r.get("query", {}).get("pages", []):
        if "imageinfo" not in p: continue
        ii = p["imageinfo"][0]; em = ii.get("extmetadata", {})
        g = lambda k: str((em.get(k, {}) or {}).get("value", ""))
        lic = g("LicenseShortName")
        out[p["title"]] = {"title": p["title"], "url": ii.get("url"), "thumb": ii.get("thumburl"),
            "w": ii.get("width"), "h": ii.get("height"), "dur": ii.get("duration"), "size": ii.get("size"),
            "mime": ii.get("mime"), "license": lic, "artist": g("Artist"), "credit": g("Credit"),
            "desc": g("ImageDescription")[:500], "date": g("DateTimeOriginal"), "query": query,
            "page": "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(p["title"].replace(" ", "_")),
            "free": any(f in lic.lower() for f in FREE) and not any(b in lic.lower() for b in ("-nc", " nc", "-nd", " nd"))}
    return out
if __name__ == "__main__":
    outpath, queries = sys.argv[1], json.load(open(sys.argv[2]))
    meta = json.load(open(outpath)) if os.path.exists(outpath) else {}
    for q in queries:
        got = collect(q)
        new = {k: v for k, v in got.items() if k not in meta}
        meta.update(new)
        print(f"{len(got):3d} hits ({len(new)} new, {sum(v['free'] for v in got.values())} free) :: {q}", flush=True)
        json.dump(meta, open(outpath, "w"), ensure_ascii=False, indent=1)
    print("TOTAL", len(meta), "free", sum(v["free"] for v in meta.values()))
