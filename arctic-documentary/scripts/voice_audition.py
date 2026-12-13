import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
from tts import synth, transcribe, cer, f0_median
TEXT = "在地球的最北端，有一片被冰雪统治的世界。每年冬天，太阳会在这里消失几个月。北极熊，是这片冰原真正的王者。"
out = []
os.makedirs(sys.argv[1], exist_ok=True)
for sid in range(int(sys.argv[2]), int(sys.argv[3])):
    x, sr = synth(TEXT, sid, 0.9)
    hyp = transcribe(x, sr)
    rec = {"sid": sid, "f0": round(f0_median(x, sr), 1), "cer": round(cer(TEXT, hyp), 3), "dur": round(len(x)/sr, 2), "hyp": hyp}
    sf.write(f"{sys.argv[1]}/sid{sid:03d}.wav", x, sr)
    out.append(rec); print(json.dumps(rec, ensure_ascii=False), flush=True)
json.dump(out, open(f"{sys.argv[1]}/audition.json", "w"), ensure_ascii=False, indent=1)
