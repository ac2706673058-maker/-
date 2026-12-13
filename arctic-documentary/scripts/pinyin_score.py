"""Score narration takes by tone-pinyin syllable error rate (homophones are not errors)."""
import json, re, sys
from pypinyin import lazy_pinyin, Style
def syl(t):
    t = re.sub(r"[^一-鿿]", "", t)
    return lazy_pinyin(t, style=Style.TONE3, neutral_tone_with_five=True)
def ed(a, b):
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            cur = d[j]; d[j] = min(d[j] + 1, d[j-1] + 1, prev + (a[i-1] != b[j-1])); prev = cur
    return d[len(b)]
lines = {l["id"]: l["speak"] for l in json.load(open(sys.argv[1]))["lines"]}
for rep_path in sys.argv[2:]:
    rep = json.load(open(rep_path))
    E = N = 0; bad = []
    for r in rep:
        a, b = syl(lines[r["id"]]), syl(r["hyp"])
        e = ed(a, b); E += e; N += len(a)
        if e: bad.append(f"{r['id']}({e})")
    dur = sum(r["dur"] for r in rep)
    f0 = sorted(r["f0"] for r in rep)[len(rep)//2]
    print(f"{rep_path.split('/')[-2]:10s} PER={E/N:.4f} errs={E:3d} dur={dur:6.1f}s f0~{f0:.0f}Hz  {' '.join(bad)}")
