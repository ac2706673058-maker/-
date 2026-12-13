"""Shared motion-graphics helpers: fonts, easing, tracked text with shadow, RGBA compositing."""
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1920, 1080, 24
NOTO = "/usr/share/fonts/opentype/noto/"
_fc = {}


def font(kind="sans", weight="Regular", size=40):
    """kind: sans|serif; SC face is index 2 in the Noto CJK collections."""
    fam = "NotoSansCJK" if kind == "sans" else "NotoSerifCJK"
    key = (fam, weight, size)
    if key not in _fc:
        _fc[key] = ImageFont.truetype(f"{NOTO}{fam}-{weight}.ttc", size, index=2)
    return _fc[key]


# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_in_out(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease_out_cubic(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_in_out_cubic(t):
    t = clamp(t)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out_expo(t):
    t = clamp(t)
    return 1.0 if t >= 1 else 1 - 2 ** (-10 * t)


def ramp(t, t0, t1):
    """0 before t0, 1 after t1, linear between."""
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return clamp((t - t0) / (t1 - t0))


def fade_window(t, t_in, t_out, d_in=0.6, d_out=0.6):
    """Opacity that fades in at t_in and out ending at t_out."""
    return ease_in_out(ramp(t, t_in, t_in + d_in)) * (1 - ease_in_out(ramp(t, t_out - d_out, t_out)))


# ---------------------------------------------------------------- text
def text_size(txt, f, tracking=0):
    if not txt:
        return 0, 0
    w = sum(f.getlength(ch) for ch in txt) + tracking * (len(txt) - 1)
    asc, desc = f.getmetrics()
    return int(np.ceil(w)), asc + desc


def draw_text(img, xy, txt, f, fill=(255, 255, 255, 255), tracking=0, anchor="lt", shadow=None, stroke=0, stroke_fill=None):
    """Draw text with optional letter tracking onto an RGBA PIL image.
    anchor: l/m/r + t/m/b. shadow=(dx,dy,blur,alpha)."""
    w, h = text_size(txt, f, tracking)
    x, y = xy
    if anchor[0] == "m":
        x -= w / 2
    elif anchor[0] == "r":
        x -= w
    if anchor[1] == "m":
        y -= h / 2
    elif anchor[1] == "b":
        y -= h
    if shadow:
        dx, dy, blur, sa = shadow
        pad = int(blur * 3) + 4
        sh = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
        sd = ImageDraw.Draw(sh)
        cx = pad
        for ch in txt:
            sd.text((cx, pad), ch, font=f, fill=255)
            cx += f.getlength(ch) + tracking
        if blur > 0:
            sh = sh.filter(ImageFilter.GaussianBlur(blur))
        col = Image.new("RGBA", sh.size, (0, 0, 0, 0))
        col.putalpha(sh.point(lambda v: int(v * sa)))
        img.alpha_composite(col, (int(x + dx - pad), int(y + dy - pad)))
    d = ImageDraw.Draw(img)
    cx = x
    for ch in txt:
        d.text((cx, y), ch, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        cx += f.getlength(ch) + tracking
    return w, h


# ---------------------------------------------------------------- compositing (numpy float RGB 0..1)
def pil_to_premult(rgba):
    a = np.asarray(rgba).astype(np.float32) / 255.0
    rgb, al = a[..., :3], a[..., 3:4]
    return rgb * al, al


def over(base, rgba_img, opacity=1.0):
    """Composite a PIL RGBA overlay (same size) over float RGB base in place."""
    if opacity <= 0:
        return base
    pm, al = pil_to_premult(rgba_img)
    al = al * opacity
    base *= (1 - al)
    base += pm * opacity
    return base


def to_uint8(rgb):
    return (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)


def gaussian_glow(rgba, radius, strength=1.0):
    """Return RGBA image of a blurred copy (for glows)."""
    g = rgba.filter(ImageFilter.GaussianBlur(radius))
    if strength != 1.0:
        r, gg, b, a = g.split()
        a = a.point(lambda v: min(255, int(v * strength)))
        g = Image.merge("RGBA", (r, gg, b, a))
    return g
