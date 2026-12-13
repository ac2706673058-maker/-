"""Polite Wikimedia Commons API client: GET, serial, Retry-After aware."""
import json, sys, time, urllib.parse, urllib.request, urllib.error
API = "https://commons.wikimedia.org/w/api.php"
UA = "ArcticDocBuilder/1.0 (non-commercial educational documentary; contact via project page) python-urllib"
_last = [0.0]
def api(params, min_gap=1.2):
    q = urllib.parse.urlencode(dict(params, format="json", formatversion=2, maxlag=5))
    for attempt in range(8):
        wait = _last[0] + min_gap - time.time()
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(API + "?" + q, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            ra = e.headers.get("Retry-After")
            delay = float(ra) if ra and ra.isdigit() else 15 * (attempt + 1)
            print(f"  HTTP {e.code}, sleeping {delay}s", file=sys.stderr)
            time.sleep(min(delay, 120))
        except Exception as e:
            print("  err", e, file=sys.stderr); time.sleep(10 * (attempt + 1))
    return {}
