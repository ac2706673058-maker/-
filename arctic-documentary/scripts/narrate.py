"""Render every narration line with one Kokoro voice; verify each with SenseVoice ASR."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
from tts import synth, transcribe, cer, f0_median
script, sid, speed, outdir = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
only = set(sys.argv[5].split(",")) if len(sys.argv) > 5 else None
os.makedirs(outdir, exist_ok=True)
lines = json.load(open(script))["lines"]
rep, tot_err, tot_len = [], 0.0, 0
for ln in lines:
    if only and ln["id"] not in only: continue
    x, sr = synth(ln["speak"], sid, speed)
    # trim leading/trailing near-silence
    env = np.abs(x) > 0.01
    if env.any():
        a, b = np.argmax(env), len(x) - np.argmax(env[::-1])
        x = x[max(0, a - int(0.03*sr)):min(len(x), b + int(0.08*sr))]
    hyp = transcribe(x, sr)
    c = cer(ln["speak"], hyp)
    n = len([ch for ch in ln["speak"] if '一' <= ch <= '鿿'])
    tot_err += c * n; tot_len += n
    sf.write(f"{outdir}/{ln['id']}.wav", x, sr)
    rep.append({"id": ln["id"], "dur": round(len(x)/sr, 2), "cer": round(c, 3), "f0": round(f0_median(x, sr), 1), "hyp": hyp})
    if c > 0: print(f"  {ln['id']} cer={c:.3f}\n    ref {ln['speak']}\n    asr {hyp}", flush=True)
json.dump(rep, open(f"{outdir}/report.json", "w"), ensure_ascii=False, indent=1)
print(f"sid={sid} speed={speed} total_dur={sum(r['dur'] for r in rep):.1f}s CER={tot_err/max(1,tot_len):.4f} chars={tot_len}", flush=True)
