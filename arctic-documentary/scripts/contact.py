"""Contact sheet: N evenly spaced frames per video, labelled with timestamps."""
import json, subprocess, sys, os, numpy as np
from PIL import Image, ImageDraw, ImageFont
FONT = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 14)
def probe(p):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", p], capture_output=True, text=True).stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    fr = v.get("avg_frame_rate", "0/1").split("/")
    return float(j["format"]["duration"]), int(v["width"]), int(v["height"]), (float(fr[0]) / float(fr[1]) if float(fr[1]) else 0), any(s["codec_type"] == "audio" for s in j["streams"])
def frame(p, t, w=320):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", p, "-frames:v", "1", "-vf", f"scale={w}:-2", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
    from io import BytesIO
    return Image.open(BytesIO(raw)).convert("RGB") if raw else Image.new("RGB", (w, w * 9 // 16))
def sheet(p, out, n=12, cols=6, w=320, t0=None, t1=None):
    dur, W, H, fps, aud = probe(p)
    a, b = (t0 or 0.5), (t1 or dur - 0.5)
    ts = np.linspace(a, b, n)
    ims = [frame(p, t, w) for t in ts]
    h = max(i.height for i in ims)
    rows = (n + cols - 1) // cols
    S = Image.new("RGB", (cols * w, rows * (h + 18) + 24), (20, 20, 20))
    d = ImageDraw.Draw(S)
    d.text((4, 2), f"{os.path.basename(p)[:90]}  {W}x{H} {fps:.2f}fps {dur:.1f}s audio={aud}", font=FONT, fill=(255, 220, 120))
    for i, (im, t) in enumerate(zip(ims, ts)):
        x, y = (i % cols) * w, 24 + (i // cols) * (h + 18)
        S.paste(im, (x, y)); d.text((x + 3, y + h), f"{t:.1f}s", font=FONT, fill=(200, 200, 200))
    S.save(out, quality=85)
if __name__ == "__main__":
    p, out = sys.argv[1], sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 12
    sheet(p, out, n=n, cols=6 if n > 6 else n)
