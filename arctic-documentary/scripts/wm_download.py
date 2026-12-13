"""Sequential, rate-limit-aware downloader for Wikimedia Commons originals listed by title."""
import json, os, re, subprocess, sys, time
meta = {}
for f in sys.argv[2].split(","):
    if os.path.exists(f): meta.update(json.load(open(f)))
titles = [l.strip() for l in open(sys.argv[1]) if l.strip() and not l.startswith("#")]
outdir = sys.argv[3]; os.makedirs(outdir, exist_ok=True)
UA = "ArcticDocBuilder/1.0 (non-commercial educational documentary) curl"
def safe(t): return re.sub(r"[^A-Za-z0-9._-]+", "_", t[5:])[:120]
for t in titles:
    if t not in meta: print("NO META", t, flush=True); continue
    url = meta[t]["url"].split("?")[0]
    out = os.path.join(outdir, safe(t))
    if os.path.exists(out) and os.path.getsize(out) == meta[t]["size"]: print("have", out, flush=True); continue
    for attempt in range(6):
        r = subprocess.run(["curl", "-s", "-L", "-A", UA, "-D", "/dev/stderr", "-o", out + ".part", "-w", "%{http_code}", url],
                           capture_output=True, text=True)
        code = r.stdout.strip()
        if code == "200" and os.path.getsize(out + ".part") == meta[t]["size"]:
            os.rename(out + ".part", out); print(f"ok {out} {meta[t]['size']/1e6:.1f}MB", flush=True); break
        ra = re.search(r"(?i)retry-after:\s*(\d+)", r.stderr)
        wait = min(int(ra.group(1)) if ra else 60 * (attempt + 1), 660)
        print(f"  {code} on {t[:60]} -> wait {wait}s", flush=True)
        time.sleep(wait)
    time.sleep(float(sys.argv[4]) if len(sys.argv) > 4 else 15)
print("DONE", flush=True)
