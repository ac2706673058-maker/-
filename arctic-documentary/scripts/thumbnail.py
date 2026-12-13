#!/usr/bin/env python3
"""YouTube thumbnail (1920x1080 and 1280x720) from the polar-bear photo used at 0:57 (ursu35, CC0).

The bear sits left of centre in the photo, so it stays on the left third and the title goes on the right.
"""
import json, os, sys
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import gfx  # noqa: E402

W, H = 1920, 1080
PICKS = json.load(open("work/meta/photo_picks.json"))
p = PICKS["ursu35"]
img = cv2.cvtColor(cv2.imread(f"work/raw/inat_orig/{p['photo_id']}.{p['ext']}"), cv2.COLOR_BGR2RGB)
ih, iw = img.shape[:2]

# crop: bear on the left third, head near the top
cw = int(sys.argv[1]) if len(sys.argv) > 1 else 1640
ch = int(round(cw * 9 / 16))
x0 = int(sys.argv[2]) if len(sys.argv) > 2 else 265
y0 = int(sys.argv[3]) if len(sys.argv) > 3 else 470
x0, y0 = max(0, min(iw - cw, x0)), max(0, min(ih - ch, y0))
crop = img[y0:y0 + ch, x0:x0 + cw]
crop = cv2.resize(crop, (W, H), interpolation=cv2.INTER_LANCZOS4 if cw < W else cv2.INTER_AREA)
f = crop.astype(np.float32) / 255.0

# grade: cool, a touch of contrast, deeper shadows
f = f * np.array([0.95, 0.99, 1.06], np.float32)
f = np.clip(f, 0, 1)
f = f * f * (3 - 2 * f) * 0.35 + f * 0.65
lum = f @ np.array([0.2126, 0.7152, 0.0722], np.float32)
f = lum[..., None] + (f - lum[..., None]) * 0.9
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
r = np.sqrt(((xx - W * 0.36) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.85)) ** 2)
f *= (1 - 0.38 * np.clip(r - 0.35, 0, 1) ** 1.6)[..., None]
# right-hand gradient for the title
g = np.clip((xx - W * 0.40) / (W * 0.60), 0, 1) ** 1.25
navy = np.array([0.02, 0.07, 0.14], np.float32)
f = f * (1 - 0.88 * g[..., None]) + navy * 0.88 * g[..., None]
gb = np.clip((yy - H * 0.72) / (H * 0.28), 0, 1) ** 1.5
f = f * (1 - 0.45 * gb[..., None]) + navy * 0.45 * gb[..., None]
base = Image.fromarray((np.clip(f, 0, 1) * 255 + 0.5).astype(np.uint8))

# text
ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
d = ImageDraw.Draw(ov)
big = gfx.font("serif", "Black", 330)
mid = gfx.font("serif", "Bold", 128)
en = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", 40)
tag = gfx.font("sans", "Bold", 40)


def tracked(draw, xy, s, fnt, fill, track):
    x, y = xy
    for ch_ in s:
        draw.text((x, y), ch_, font=fnt, fill=fill)
        x += fnt.getlength(ch_) + track
    return x


X = 1130
sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
sd = ImageDraw.Draw(sh)
for dd, fill in ((sd, (0, 8, 20, 200)), (d, (255, 255, 255, 255))):
    off = 8 if dd is sd else 0
    tracked(dd, (X + off, 120 + off), "北极", big, fill, 24)
    tracked(dd, (X + 6 + off, 520 + off), "冰封王国", mid, fill if dd is sd else (196, 232, 255, 255), 26)
sh = sh.filter(ImageFilter.GaussianBlur(14))
# accent bar + English line + tag
d.rectangle([X + 8, 700, X + 8 + 150, 708], fill=(120, 205, 255, 255))
tracked(d, (X + 8, 740), "ARCTIC · KINGDOM OF ICE", en, (225, 240, 255, 235), 9)
pill_txt = "自然纪录片"
tw_ = sum(tag.getlength(c) + 6 for c in pill_txt) - 6
d.rounded_rectangle([X + 8, 830, X + 8 + tw_ + 56, 900], radius=35, fill=(255, 196, 64, 255))
tracked(d, (X + 36, 840), pill_txt, tag, (20, 24, 32, 255), 6)

out = Image.alpha_composite(Image.alpha_composite(base.convert("RGBA"), sh), ov).convert("RGB")
os.makedirs("output", exist_ok=True)
out.save("output/thumbnail_1920x1080.jpg", quality=92, subsampling=0)
out.resize((1280, 720), Image.LANCZOS).save("output/thumbnail_1280x720.jpg", quality=92, subsampling=0)
print("wrote output/thumbnail_1920x1080.jpg and output/thumbnail_1280x720.jpg", (x0, y0, cw, ch))
