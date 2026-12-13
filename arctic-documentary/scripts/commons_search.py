"""Collect freely licensed Arctic media from Wikimedia Commons (categories + keyword search)."""
import json, sys, time, urllib.parse, urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA = "ArcticDocBuilder/1.0 (educational documentary edit; python-urllib)"
FREE = ("public domain", "pd", "cc0", "cc by", "cc-by", "no restrictions")

def api(params):
    data = urllib.parse.urlencode(dict(params, format="json", formatversion=2)).encode()
    last = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(API, data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except Exception as e:
            last = e
            time.sleep(3 + attempt * 5)
    print("API FAIL", params.get("srsearch") or params.get("cmtitle") or "info", repr(last), file=sys.stderr)
    return {}

def search(term, kind, limit=50):
    res = api({"action": "query", "list": "search", "srsearch": f"{term} filetype:{kind}", "srnamespace": 6, "srlimit": limit})
    return [s["title"] for s in res.get("query", {}).get("search", [])]

def category(cat, kind, depth=1, seen=None):
    seen = seen if seen is not None else set()
    if cat in seen: return []
    seen.add(cat)
    titles, cont = [], {}
    while True:
        res = api(dict({"action": "query", "list": "categorymembers", "cmtitle": cat, "cmlimit": 200,
                        "cmtype": "file|subcat"}, **cont))
        for m in res.get("query", {}).get("categorymembers", []):
            if m["ns"] == 14 and depth > 0:
                titles += category(m["title"], kind, depth - 1, seen)
            elif m["ns"] == 6:
                titles.append(m["title"])
        if "continue" in res and len(titles) < 600:
            cont = {"cmcontinue": res["continue"]["cmcontinue"]}
        else:
            break
    return titles

def info(titles):
    out = {}
    for i in range(0, len(titles), 25):
        chunk = titles[i:i+25]
        res = api({"action": "query", "titles": "|".join(chunk), "prop": "imageinfo",
                   "iiprop": "url|size|mime|extmetadata|mediatype", "iiurlwidth": 480,
                   "iiextmetadatafilter": "LicenseShortName|Artist|Credit|ImageDescription|DateTimeOriginal"})
        for p in res.get("query", {}).get("pages", []):
            if "imageinfo" not in p: continue
            ii = p["imageinfo"][0]
            em = ii.get("extmetadata", {})
            g = lambda k: str((em.get(k, {}) or {}).get("value", ""))
            out[p["title"]] = {
                "title": p["title"], "url": ii.get("url"), "thumb": ii.get("thumburl"),
                "w": ii.get("width"), "h": ii.get("height"), "dur": ii.get("duration"),
                "size": ii.get("size"), "mime": ii.get("mime"), "mediatype": ii.get("mediatype"),
                "license": g("LicenseShortName"), "artist": g("Artist"), "credit": g("Credit"),
                "desc": g("ImageDescription")[:500], "date": g("DateTimeOriginal"),
                "page": "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(p["title"].replace(" ", "_")),
            }
        time.sleep(0.3)
    return out

if __name__ == "__main__":
    kind, outpath, spec = sys.argv[1], sys.argv[2], json.load(open(sys.argv[3]))
    found = {}
    for cat in spec.get("categories", []):
        for t in category(cat, kind, depth=spec.get("depth", 1)):
            found.setdefault(t, cat)
        time.sleep(0.3)
    for term in spec.get("terms", []):
        for t in search(term, kind):
            found.setdefault(t, term)
        time.sleep(0.3)
    print("titles:", len(found), file=sys.stderr)
    meta = info(list(found))
    for k, v in meta.items():
        v["query"] = found[k]
        lic = (v["license"] or "").lower()
        v["free"] = any(f in lic for f in FREE) and not any(b in lic.replace("cc by-sa", "") for b in ("-nc", " nc", "-nd", " nd"))
    json.dump(meta, open(outpath, "w"), ensure_ascii=False, indent=1)
    print(len(meta), "items;", sum(v["free"] for v in meta.values()), "free")
