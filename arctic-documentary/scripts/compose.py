#!/usr/bin/env python3
"""Final compositor: renders work/build/edl.json + the narration timeline to 1080p24.

  compose.py still T[,T...] OUTDIR       render single frames as JPEG (QA)
  compose.py chunk F0 F1 OUT.mp4         render frames [F0, F1) to an H.264 chunk
  compose.py all OUT.mp4 [JOBS]          render all chunks in parallel and concatenate (no audio)

Per frame: plate (video decode via ffmpeg / photo Ken Burns via cv2.warpAffine)
-> per-shot grade -> transition -> card dimming -> vignette -> grain -> overlays -> fades.
"""
import json, os, sys, math, subprocess, re
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gfx  # noqa: E402
from gfx import W, H, FPS, clamp, ease_in_out, ease_out_cubic, ramp  # noqa: E402

ROOT = os.path.dirname(HERE)
os.chdir(ROOT)
EDL = json.load(open("work/build/edl.json"))
TL = json.load(open("work/build/timeline.json"))
PICKS = json.load(open("work/meta/photo_picks.json"))
SHOTS = EDL["shots"]
TOTAL = EDL["total"]
NFR = int(round(TOTAL * FPS))
FRB = W * H * 3
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
WHITE = (244, 246, 248, 255)
AMBER = (236, 176, 84)

cv2.setNumThreads(2)

# ------------------------------------------------------------------ fonts
INTER = "/usr/share/fonts/opentype/inter/"
_lf = {}


def latin(weight="Light", size=24, italic=False):
    name = f"Inter-{weight}{'Italic' if italic else ''}.otf"
    if weight == "Regular":
        name = "Inter-Italic.otf" if italic else "Inter-Regular.otf"
    key = (name, size)
    if key not in _lf:
        _lf[key] = ImageFont.truetype(INTER + name, size)
    return _lf[key]


def sans(weight, size):
    return gfx.font("sans", weight, size)


def serif(weight, size):
    return gfx.font("serif", weight, size)


# ------------------------------------------------------------------ patches & compositing
class Patch:
    """Premultiplied float RGBA patch with a logical origin (ox, oy) inside it."""
    __slots__ = ("pm", "a", "w", "h", "ox", "oy", "tw", "th")

    def __init__(self, rgba, ox=0, oy=0, tw=0, th=0):
        arr = np.asarray(rgba, dtype=np.float32) * (1.0 / 255.0)
        self.a = np.ascontiguousarray(arr[..., 3:4])
        self.pm = np.ascontiguousarray(arr[..., :3] * self.a)
        self.h, self.w = arr.shape[:2]
        self.ox, self.oy, self.tw, self.th = ox, oy, tw, th


def text_img(txt, f, fill=WHITE, tracking=0, shadows=(), pad=None):
    """Render tracked text with stacked soft shadows. Returns PIL RGBA, origin and text box size."""
    tw, th = gfx.text_size(txt, f, tracking)
    if pad is None:
        pad = max([int(b * 3 + abs(dx) + abs(dy)) + 6 for dx, dy, b, a in shadows] + [6])
    Wp, Hp = tw + 2 * pad, th + 2 * pad
    m = Image.new("L", (Wp, Hp), 0)
    d = ImageDraw.Draw(m)
    x = pad
    for ch in txt:
        d.text((x, pad), ch, font=f, fill=255)
        x += f.getlength(ch) + tracking
    out = Image.new("RGBA", (Wp, Hp), (0, 0, 0, 0))
    for dx, dy, blur, al in shadows:
        sm = m.filter(ImageFilter.GaussianBlur(blur)) if blur > 0 else m
        sm = ImageChops.offset(sm, int(dx), int(dy))
        layer = Image.new("RGBA", (Wp, Hp), (0, 0, 0, 0))
        layer.putalpha(sm.point(lambda v, al=al: int(v * al)))
        out = Image.alpha_composite(out, layer)
    col = Image.new("RGBA", (Wp, Hp), tuple(fill[:3]) + (0,))
    fa = fill[3] if len(fill) > 3 else 255
    col.putalpha(m.point(lambda v: v * fa // 255))
    out = Image.alpha_composite(out, col)
    return out, pad, pad, tw, th


def tpatch(txt, f, **kw):
    img, ox, oy, tw, th = text_img(txt, f, **kw)
    return Patch(img, ox, oy, tw, th)


def comp(base, P, x, y, op=1.0, s=1.0, colmask=None):
    """Composite patch P so that its origin lands at (x, y), optionally scaled about the origin."""
    if op <= 0.002:
        return
    if s == 1.0 and float(x).is_integer() and float(y).is_integer() and colmask is None:
        X0, Y0 = int(x) - P.ox, int(y) - P.oy
        pm, a = P.pm, P.a
    else:
        x0, y0 = x - P.ox * s, y - P.oy * s
        X0, Y0 = int(math.floor(x0)), int(math.floor(y0))
        ww, hh = int(math.ceil(P.w * s)) + 2, int(math.ceil(P.h * s)) + 2
        M = np.float32([[s, 0, x0 - X0], [0, s, y0 - Y0]])
        a_src = P.a[..., 0]
        pm_src = P.pm
        if colmask is not None:
            a_src = a_src * colmask[None, :]
            pm_src = pm_src * colmask[None, :, None]
        pm = cv2.warpAffine(pm_src, M, (ww, hh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        a = cv2.warpAffine(a_src, M, (ww, hh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)[..., None]
    h, w = a.shape[:2]
    bx0, by0 = max(0, X0), max(0, Y0)
    bx1, by1 = min(W, X0 + w), min(H, Y0 + h)
    if bx1 <= bx0 or by1 <= by0:
        return
    px0, py0 = bx0 - X0, by0 - Y0
    aa = a[py0:py0 + by1 - by0, px0:px0 + bx1 - bx0]
    pp = pm[py0:py0 + by1 - by0, px0:px0 + bx1 - bx0]
    reg = base[by0:by1, bx0:bx1]
    if op < 0.999:
        aa = aa * op
        pp = pp * op
    reg *= (1.0 - aa)
    reg += pp


def rounded_rect_rgba(w, h, r, fill=None, outline=None, width=2, ss=3):
    img = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([width * ss / 2, width * ss / 2, w * ss - 1 - width * ss / 2, h * ss - 1 - width * ss / 2],
                        radius=r * ss, fill=fill, outline=outline, width=int(width * ss) if outline else 0)
    return img.resize((w, h), Image.LANCZOS)


def soft_box(w, h, alpha=0.4, blur=40):
    """A soft dark backing to keep graphics readable over bright footage."""
    pad = blur * 2
    img = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
    ImageDraw.Draw(img).rounded_rectangle([pad, pad, pad + w, pad + h], radius=blur, fill=int(255 * alpha))
    img = img.filter(ImageFilter.GaussianBlur(blur))
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.putalpha(img)
    return Patch(out, pad, pad)


# ------------------------------------------------------------------ look
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
_r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / math.sqrt(2)
VIG = (1.0 - 0.30 * np.clip(_r, 0, 1) ** 2.3)[..., None].astype(np.float32)
VIG3 = np.ascontiguousarray(np.repeat(VIG, 3, axis=2))
del yy, xx, _r
_rng = np.random.default_rng(7)
GRAIN = []
for _i in range(6):
    g = _rng.standard_normal((H, W)).astype(np.float32)
    g = cv2.GaussianBlur(g, (0, 0), 0.65)
    g /= g.std()
    GRAIN.append(g[..., None])
SPLIT = np.array([-0.010, 0.000, 0.016], np.float32)


_lut_cache = {}


def grade_lut(g):
    """Per-channel 256-entry float LUT: exposure, white balance, black point, S-curve contrast."""
    key = json.dumps(g, sort_keys=True)
    if key not in _lut_cache:
        x = np.arange(256, dtype=np.float32) / 255.0
        e = 2.0 ** g.get("exp", 0.0)
        temp = g.get("temp", 0.0)
        gains = [e * (1 + 0.09 * temp), e * (1 - 0.02 * abs(temp)), e * (1 - 0.09 * temp)]
        blk = g.get("black", 0.0)
        con = g.get("con", 1.0)
        chans = []
        for gn in gains:
            y = np.clip((x - blk) / (1.0 - blk) * gn, 0.0, 1.0)
            y = y + (con - 1.0) * (y * y * (3.0 - 2.0 * y) - y)
            chans.append(y)
        _lut_cache[key] = np.stack(chans, axis=-1).reshape(256, 1, 3).astype(np.float32)
    return _lut_cache[key]


def grade_u8(u8, g):
    """uint8 RGB plate -> graded float32 RGB (0..1)."""
    if not g:
        img = u8.astype(np.float32)
        img *= (1.0 / 255.0)
        return img
    img = cv2.LUT(u8, grade_lut(g))
    sat = g.get("sat", 1.0)
    if sat != 1.0:
        M = (1.0 - sat) * np.tile(LUMA, (3, 1)) + sat * np.eye(3, dtype=np.float32)
        img = cv2.transform(img, M.astype(np.float32))
    # cool split-tone in the shadows
    l = cv2.transform(img, LUMA.reshape(1, 3))
    sh = cv2.max(1.0 - 2.4 * l, 0.0)
    sh = cv2.multiply(sh, sh)
    img += cv2.merge([sh * float(SPLIT[0]), sh * float(SPLIT[1]), sh * float(SPLIT[2])])
    return img


# ------------------------------------------------------------------ plates
def content_start(i):
    s = SHOTS[i]
    tr = s.get("trans")
    if tr and tr["type"] == "dissolve":
        return s["t0"] - tr["dur"] / 2
    return s["t0"]


class VideoReader:
    def __init__(self, i):
        self.s = SHOTS[i]
        self.cs = content_start(i)
        self.p = None
        self.nf = None
        self.last = None
        self.eof = False

    def _open(self, f):
        s = self.s
        st = max(0.0, s["in_"] + (f / FPS - self.cs) * s["speed"])
        vf = [f"setpts=(PTS-STARTPTS)/{s['speed']}"]
        if s.get("blend"):
            vf.append("framerate=fps=24:interp_start=0:interp_end=255:scene=100")
        else:
            vf.append("fps=24")
        if s.get("crop"):
            x0, y0, x1, y1 = s["crop"]
            vf.append(f"crop=w=iw*{x1 - x0}:h=ih*{y1 - y0}:x=iw*{x0}:y=ih*{y0}")
        sc = f"scale={W}:{H}:flags=lanczos+accurate_rnd+full_chroma_int"
        if s["src"] in ("zig", "arc", "oib", "sea", "tun", "nl"):
            sc += ":in_color_matrix=bt709:in_range=tv"
        vf.append(sc)
        vf.append("format=rgb24")
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{st:.4f}", "-i", s["path"], "-an",
               "-vf", ",".join(vf), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=FRB * 2)
        self.nf = f
        self.eof = False

    def get(self, f):
        if self.p is None or f != self.nf:
            self.close()
            self._open(f)
        if not self.eof:
            buf = self.p.stdout.read(FRB)
            if len(buf) == FRB:
                self.last = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            else:
                self.eof = True
        self.nf = f + 1
        if self.last is None:
            raise RuntimeError(f"no frames from {self.s['path']} at f={f}")
        return self.last

    def close(self):
        if self.p is not None:
            try:
                self.p.stdout.close()
            except Exception:
                pass
            self.p.kill()
            self.p.wait()
            self.p = None


def kb_rect_norm(s, t, aspect):
    """Ken Burns crop rect (normalized x0, y0, w, h) at time t. aspect = image W/H."""
    u = (t - s["t0"]) / (s["t1"] - s["t0"])
    (ax, ay, aw), (bx, by, bw) = s["kb0"], s["kb1"]
    cx = ax + (bx - ax) * u
    cy = ay + (by - ay) * u
    w = math.exp(math.log(aw) + (math.log(bw) - math.log(aw)) * u)
    h = w * aspect * 9 / 16
    if h > 1.0:
        h = 1.0
        w = h * 16 / 9 / aspect
    w = min(w, 1.0)
    x0 = clamp(cx - w / 2, 0.0, 1.0 - w)
    y0 = clamp(cy - h / 2, 0.0, 1.0 - h)
    return x0, y0, w, h


class PhotoSrc:
    def __init__(self, i):
        s = self.s = SHOTS[i]
        img = cv2.imread(s["path"], cv2.IMREAD_COLOR)
        if img is None:
            raise RuntimeError(s["path"])
        img = np.ascontiguousarray(img[:, :, ::-1])
        H0, W0 = img.shape[:2]
        self.aspect = W0 / H0
        wmax = max(s["kb0"][2], s["kb1"][2]) * W0
        k = min(1.0, 1.35 * W / wmax)
        if k < 0.999:
            img = cv2.resize(img, (round(W0 * k), round(H0 * k)), interpolation=cv2.INTER_AREA)
        self.IH, self.IW = img.shape[:2]
        up = W / (min(s["kb0"][2], s["kb1"][2]) * self.IW)
        amt = clamp((up - 1.0) * 0.7, 0.0, 0.5)
        if amt > 0.02:
            f = img.astype(np.float32)
            bl = cv2.GaussianBlur(f, (0, 0), 1.1)
            img = np.clip(f + amt * (f - bl), 0, 255).astype(np.uint8)
        self.img = img

    def frame(self, t):
        x0, y0, w, h = kb_rect_norm(self.s, t, self.aspect)
        rw, rh = w * self.IW, h * self.IH
        sx, sy = rw / W, rh / H
        M = np.float32([[sx, 0, x0 * self.IW + 0.5 * sx - 0.5], [0, sy, y0 * self.IH + 0.5 * sy - 0.5]])
        return cv2.warpAffine(self.img, M, (W, H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REFLECT101)


class Plates:
    def __init__(self):
        self.open = {}

    def get(self, i, f):
        s = SHOTS[i]
        if i not in self.open:
            self.open[i] = VideoReader(i) if s["kind"] == "video" else PhotoSrc(i)
        o = self.open[i]
        u8 = o.get(f) if s["kind"] == "video" else o.frame(f / FPS)
        return grade_u8(np.ascontiguousarray(u8), s.get("grade"))

    def gc(self, t):
        for i in list(self.open):
            s = SHOTS[i]
            if t > s["t1"] + 1.2 or t < s["t0"] - 1.2:
                o = self.open.pop(i)
                if isinstance(o, VideoReader):
                    o.close()

    def close(self):
        for o in self.open.values():
            if isinstance(o, VideoReader):
                o.close()
        self.open = {}


T0S = [s["t0"] for s in SHOTS]


def shot_at(t):
    lo, hi = 0, len(SHOTS) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if T0S[mid] <= t + 1e-9:
            lo = mid
        else:
            hi = mid - 1
    return lo


def base_frame(plates, f):
    t = f / FPS
    i = shot_at(t)
    s = SHOTS[i]
    nxt = SHOTS[i + 1] if i + 1 < len(SHOTS) else None
    tr = s.get("trans")
    ntr = nxt.get("trans") if nxt else None
    if tr and tr["type"] == "dissolve" and i > 0 and t < s["t0"] + tr["dur"] / 2:
        a = ease_in_out((t - (s["t0"] - tr["dur"] / 2)) / tr["dur"])
        A, B = plates.get(i - 1, f), plates.get(i, f)
        A *= (1 - a)
        A += B * a
        img = A
    elif ntr and ntr["type"] == "dissolve" and t >= nxt["t0"] - ntr["dur"] / 2:
        a = ease_in_out((t - (nxt["t0"] - ntr["dur"] / 2)) / ntr["dur"])
        A, B = plates.get(i, f), plates.get(i + 1, f)
        A *= (1 - a)
        A += B * a
        img = A
    else:
        img = plates.get(i, f)
    if tr and tr["type"] == "dip" and t < s["t0"] + tr["dur"] / 2:
        img *= ease_in_out((t - s["t0"]) / (tr["dur"] / 2))
    if ntr and ntr["type"] == "dip" and t >= nxt["t0"] - ntr["dur"] / 2:
        img *= 1 - ease_in_out((t - (nxt["t0"] - ntr["dur"] / 2)) / (ntr["dur"] / 2))
    return img, s


# ------------------------------------------------------------------ subtitles
SUB_F = None


def speech_info(path):
    x, sr = sf.read(path, dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    hop = int(sr * 0.01)
    n = len(x) // hop
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    thr = max(-42.0, db.max() - 34.0)
    act = db > thr
    idx = np.nonzero(act)[0]
    on, off = idx[0] * 0.01, (idx[-1] + 1) * 0.01
    pauses = []
    run = 0
    for k in range(idx[0], idx[-1] + 1):
        if not act[k]:
            run += 1
        else:
            if run >= 8:
                pauses.append((k - run / 2) * 0.01)
            run = 0
    return on, off, pauses


def vis_len(s):
    n = 0.0
    for ch in s:
        if ord(ch) < 128:
            n += 0.55
        elif ch in "，。；：、！？“”——":
            n += 0.6
        else:
            n += 1.0
    return n


def split_lines(text, maxlen=21.0):
    """One subtitle line per sentence; long sentences split at the most balanced pause."""
    sents = re.findall(r"[^。！？]+[。！？]?", text)
    lines = []
    for st in sents:
        lines += _split_balanced(st, maxlen)
    return lines


def _split_balanced(s, maxlen):
    if vis_len(clean_sub(s)) <= maxlen:
        return [s]
    cands = []
    for m in re.finditer(r"(——|[，；：、])", s):
        if 0 < m.end() < len(s):
            pen = 6.0 if m.group(0) == "、" else 0.0
            cands.append((m.end(), pen))
    if not cands:
        return [s]
    c, _ = min(cands, key=lambda cp: max(vis_len(s[:cp[0]]), vis_len(s[cp[0]:])) + cp[1])
    return _split_balanced(s[:c], maxlen) + _split_balanced(s[c:], maxlen)


def clean_sub(s):
    s = s.strip()
    s = re.sub(r"[，。；：、]+$", "", s)
    s = re.sub(r"——$", "", s)
    s = re.sub(r"[，；。：]", "　", s)
    return s


def build_cues():
    cues = []
    narr = TL["narration"]
    for k, n in enumerate(narr):
        on, off, pauses = speech_info(f"work/build/narration/{n['id']}.wav")
        lines = split_lines(n["text"])
        wts = [vis_len(clean_sub(l)) + 0.6 for l in lines]
        tot = sum(wts)
        bounds = []
        acc = 0.0
        for j in range(len(lines) - 1):
            acc += wts[j]
            est = on + (off - on) * acc / tot
            near = [p for p in pauses if abs(p - est) < 0.75]
            bounds.append(min(near, key=lambda p: abs(p - est)) if near else est)
        nxt_start = narr[k + 1]["start"] if k + 1 < len(narr) else 1e9
        edges = [n["start"] + on - 0.06] + [n["start"] + b - 0.04 for b in bounds] + \
                [min(n["start"] + off + 0.35, nxt_start - 0.08)]
        for j, l in enumerate(lines):
            cues.append(dict(t0=round(edges[j], 3), t1=round(edges[j + 1], 3), text=clean_sub(l), id=n["id"],
                             fin=(j == 0), fout=(j == len(lines) - 1)))
    return cues


class Subtitles:
    def __init__(self):
        self.cues = build_cues()
        self.f = sans("Medium", 48)
        self.cache = {}
        self.zones = EDL.get("sub_zones", [])

    def patch(self, txt):
        if txt not in self.cache:
            self.cache[txt] = tpatch(txt, self.f, tracking=1,
                                     shadows=[(0, 2, 2.2, 0.85), (0, 3, 9, 0.55), (0, 0, 22, 0.25)])
        return self.cache[txt]

    def draw(self, img, t):
        for c in self.cues:
            if c["t0"] <= t < c["t1"]:
                op = 1.0
                if c["fin"]:
                    op = min(op, ramp(t, c["t0"], c["t0"] + 0.12))
                if c["fout"]:
                    op = min(op, 1 - ramp(t, c["t1"] - 0.15, c["t1"]))
                P = self.patch(c["text"])
                cx = W / 2
                for z in self.zones:
                    if z["t0"] <= t < z["t1"]:
                        cx = z["cx"]
                comp(img, P, int(round(cx - P.tw / 2)), 1012 - P.th, op)


# ------------------------------------------------------------------ overlays
class Title:
    """Opening title (and the calmer end title)."""

    def __init__(self, o, calm=False):
        self.o, self.calm = o, calm
        big = serif("SemiBold", 210 if not calm else 170)
        self.big_img, self.bo, _, self.bw, self.bh = text_img(o["zh"], big, tracking=90 if not calm else 70,
                                                               shadows=[(0, 3, 4, 0.35), (0, 6, 24, 0.55)], pad=70)
        self.sub_f = serif("Medium", 58 if not calm else 50)
        self.sub_final = tpatch(o["sub"], self.sub_f, tracking=40, shadows=[(0, 2, 3, 0.45), (0, 3, 12, 0.55)])
        self.en = tpatch(o["en"], latin("Regular", 26), tracking=11, shadows=[(0, 1, 2, 0.6), (0, 2, 8, 0.5)])
        self.glow = Patch(gfx.gaussian_glow(self.big_img, 28, 0.9), self.bo, self.bo)
        self.cy = 430 if not calm else 450
        sw, sh = 1500, 760
        m = Image.new("L", (sw, sh), 0)
        ImageDraw.Draw(m).ellipse([170, 150, sw - 170, sh - 150], fill=255)
        m = m.filter(ImageFilter.GaussianBlur(110))
        im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        im.putalpha(m.point(lambda v: int(v * 0.42)))
        self.scrim = Patch(im, sw // 2, sh // 2)

    def draw(self, img, t):
        o = self.o
        if not (o["t0"] <= t < o["t1"]):
            return
        tau = t - o["t0"]
        D = o["t1"] - o["t0"]
        out = 1 - ease_in_out(ramp(tau, D - 0.75, D))
        cyb = self.cy
        comp(img, self.scrim, W // 2, cyb + 110, ease_in_out(ramp(tau, 0.0, 0.8)) * out)
        if self.calm:
            a_big = ease_in_out(ramp(tau, 0.15, 1.3))
            blur = 6 * (1 - ease_out_cubic(ramp(tau, 0.15, 1.6)))
            sc = 1.0 + 0.012 * tau
        else:
            a_big = ease_out_cubic(ramp(tau, 0.0, 0.35))
            blur = 14 * (1 - ease_out_cubic(ramp(tau, 0.0, 1.2)))
            sc = 1.07 - 0.07 * ease_out_cubic(ramp(tau, 0.0, 1.6)) + 0.010 * tau
        blur += 8 * (1 - out)
        if not self.calm and tau < 2.5:  # light bloom on the hit
            comp(img, self.glow, W / 2 - self.bw / 2 * sc, cyb - self.bh / 2 * sc, 0.55 * (1 - ramp(tau, 0.1, 2.5)) * a_big, s=sc)
        bi = self.big_img.filter(ImageFilter.GaussianBlur(blur)) if blur > 0.35 else self.big_img
        P = Patch(bi, self.bo, self.bo)
        comp(img, P, W / 2 - self.bw / 2 * sc, cyb - self.bh / 2 * sc, a_big * out, s=sc)
        # subtitle with tracking settle
        a_sub = ease_in_out(ramp(tau, 0.9, 1.8)) * out
        if a_sub > 0:
            k = ease_out_cubic(ramp(tau, 0.9, 2.0))
            if k < 0.999:
                trk = 40 + 34 * (1 - k)
                P2 = tpatch(self.o["sub"], self.sub_f, tracking=trk, shadows=[(0, 2, 3, 0.45), (0, 3, 12, 0.55)])
            else:
                P2 = self.sub_final
            ys = cyb + self.bh / 2 * 0.62 + 40
            comp(img, P2, int(round(W / 2 - P2.tw / 2)), int(round(ys)), a_sub)
            # thin rule
            lw = 420 * ease_in_out(ramp(tau, 1.3, 2.3))
            if lw > 2:
                y = int(ys + P2.th + 22)
                x0 = int(W / 2 - lw / 2)
                img[y:y + 2, x0:x0 + int(lw)] *= (1 - 0.75 * a_sub)
                img[y:y + 2, x0:x0 + int(lw)] += 0.75 * a_sub
            a_en = ease_in_out(ramp(tau, 1.7, 2.6)) * out
            comp(img, self.en, int(round(W / 2 - self.en.tw / 2)), int(ys + P2.th + 44), a_en)

    def dim(self, t):
        o = self.o
        if not (o["t0"] <= t < o["t1"]):
            return 0.0
        tau = t - o["t0"]
        D = o["t1"] - o["t0"]
        return o.get("dim", 0.18) * ease_in_out(ramp(tau, 0, 0.8)) * (1 - ease_in_out(ramp(tau, D - 0.75, D)))


class Chapter:
    def __init__(self, o):
        self.o = o
        self.num = tpatch(o["num"], sans("Regular", 34), tracking=14, shadows=[(0, 1, 2, 0.6), (0, 2, 8, 0.6)])
        self.tf = serif("SemiBold", 104)
        self.title_final = tpatch(o["zh"], self.tf, tracking=30, shadows=[(0, 3, 12, 0.55)])
        self.en = tpatch(o["en"], latin("Regular", 26), tracking=10, shadows=[(0, 1, 2, 0.6), (0, 2, 8, 0.6)])
        self.scrim = None
        if o.get("scrim"):
            sw, sh = 1100, 520
            m = Image.new("L", (sw, sh), 0)
            ImageDraw.Draw(m).ellipse([80, 60, sw - 80, sh - 60], fill=255)
            m = m.filter(ImageFilter.GaussianBlur(70))
            im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
            im.putalpha(m.point(lambda v: int(v * o["scrim"])))
            self.scrim = Patch(im, sw // 2, sh // 2)

    def env(self, t):
        o = self.o
        tau = t - o["t0"]
        D = o["t1"] - o["t0"]
        return tau, D, 1 - ease_in_out(ramp(tau, D - 0.6, D))

    def draw(self, img, t):
        o = self.o
        if not (o["t0"] <= t < o["t1"]):
            return
        tau, D, out = self.env(t)
        if self.scrim is not None:
            comp(img, self.scrim, W // 2, 545, ease_in_out(ramp(tau, 0, 0.6)) * out)
        a_num = ease_in_out(ramp(tau, 0.15, 0.8)) * out
        dy = 10 * (1 - ease_out_cubic(ramp(tau, 0.15, 0.9)))
        comp(img, self.num, int(W / 2 - self.num.tw / 2), int(412 + dy), a_num)
        a_t = ease_in_out(ramp(tau, 0.3, 1.15)) * out
        k = ease_out_cubic(ramp(tau, 0.3, 1.5))
        if k < 0.999:
            P = tpatch(o["zh"], self.tf, tracking=30 + 40 * (1 - k), shadows=[(0, 3, 12, 0.55)])
        else:
            P = self.title_final
        comp(img, P, int(round(W / 2 - P.tw / 2)), 466, a_t)
        lw = 150 * ease_in_out(ramp(tau, 0.7, 1.5))
        if lw > 2:
            y = 466 + P.th + 14
            x0 = int(W / 2 - lw / 2)
            a = 0.7 * out
            img[y:y + 2, x0:x0 + int(lw)] *= (1 - a)
            img[y:y + 2, x0:x0 + int(lw)] += a
        a_en = ease_in_out(ramp(tau, 0.9, 1.7)) * out
        comp(img, self.en, int(W / 2 - self.en.tw / 2), 466 + P.th + 34, a_en)

    def dim(self, t):
        o = self.o
        if not (o["t0"] - 0.0 <= t < o["t1"]):
            return 0.0
        tau, D, out = self.env(t)
        return o.get("dim", 0.4) * ease_in_out(ramp(tau, 0, 0.5)) * out


STATUS = {"VU": ("易危", (236, 176, 84)), "LC": ("无危", (132, 200, 156)), "EN": ("濒危", (232, 110, 80))}


class LowerThird:
    def __init__(self, o):
        self.o = o
        self.name = tpatch(o["zh"], sans("Medium", 50), tracking=4, shadows=[(0, 2, 3, 0.6), (0, 2, 12, 0.35)])
        self.lat = tpatch(o["latin"], latin("Regular", 28, italic=True), fill=(236, 240, 244, 255), tracking=0,
                          shadows=[(0, 1, 2, 0.7), (0, 2, 10, 0.45)])
        zh, col = STATUS[o["status"]]
        lab = f"{zh} {o['status']}"
        f3 = sans("Medium", 22)
        tw, th = gfx.text_size(lab, f3, 2)
        pw, ph = tw + 30, 38
        pill = rounded_rect_rgba(pw, ph, 18, fill=(12, 18, 26, 150), outline=col + (240,), width=2)
        d = ImageDraw.Draw(pill)
        x = 15
        asc, desc = f3.getmetrics()
        for ch in lab:
            d.text((x, (ph - (asc + desc)) / 2 - 1), ch, font=f3, fill=col + (255,))
            x += f3.getlength(ch) + 2
        self.pill = Patch(pill)
        self.pw, self.ph = pw, ph
        self.x0, self.y0 = 116, 806

    def draw(self, img, t):
        o = self.o
        if not (o["t0"] <= t < o["t1"]):
            return
        tau = t - o["t0"]
        D = o["t1"] - o["t0"]
        out = 1 - ease_in_out(ramp(tau, D - 0.5, D))
        x0, y0 = self.x0, self.y0
        # accent bar
        bh = int(96 * ease_out_cubic(ramp(tau, 0.0, 0.45)))
        if bh > 1:
            a = 0.92 * out
            reg = img[y0 + 8:y0 + 8 + bh, x0:x0 + 3]
            reg *= (1 - a)
            reg += a
        # name: soft wipe from the left
        k = ease_out_cubic(ramp(tau, 0.12, 0.75))
        P = self.name
        cut = k * (P.w + 30)
        cols = np.clip((cut - np.arange(P.w, dtype=np.float32)) / 30.0, 0, 1)
        comp(img, P, x0 + 22, y0, out, s=1.0, colmask=cols)
        a_l = ease_in_out(ramp(tau, 0.4, 0.95)) * out
        dx = -12 * (1 - ease_out_cubic(ramp(tau, 0.4, 1.0)))
        comp(img, self.lat, x0 + 24 + dx, y0 + 64, a_l)
        a_p = ease_in_out(ramp(tau, 0.55, 0.95)) * out
        comp(img, self.pill, x0 + 22 + P.tw + 20, y0 + (P.th - self.ph) // 2 + 4, a_p)


class Stat:
    def __init__(self, o):
        self.o = o
        self.nf = sans("Light", 150)
        self.uf = sans("Regular", 46)
        self.cache = {}
        self.units = [tpatch(it["unit"], self.uf, tracking=2, shadows=[(0, 2, 8, 0.5)]) for it in o["items"]]
        self.label = tpatch(o["label"], sans("Regular", 34), tracking=1, shadows=[(0, 2, 3, 0.6), (0, 2, 10, 0.55)])
        self.note = tpatch(o["note"], sans("Regular", 23), fill=(225, 230, 236, 220), tracking=1, shadows=[(0, 1, 2, 0.6), (0, 1, 6, 0.5)])
        n = len(o["items"])
        self.hh = 30 + n * 168 + 110
        self.box = soft_box(660, self.hh, alpha=o.get("box", 0.5), blur=60)

    def num(self, s):
        if s not in self.cache:
            self.cache[s] = tpatch(s, self.nf, tracking=0, shadows=[(0, 3, 10, 0.5)])
        return self.cache[s]

    def draw(self, img, t):
        o = self.o
        if not (o["t0"] <= t < o["t1"]):
            return
        tau = t - o["t0"]
        D = o["t1"] - o["t0"]
        env = ease_in_out(ramp(tau, 0, 0.5)) * (1 - ease_in_out(ramp(tau, D - 0.5, D)))
        x = o["x"] + 24 * (1 - ease_out_cubic(ramp(tau, 0, 0.7)))
        y = o["y"]
        comp(img, self.box, int(x) - 40, y - 30, env)
        # accent line
        a = env
        img[y:y + 3, int(x):int(x) + 56] *= (1 - a)
        img[y:y + 3, int(x):int(x) + 56] += np.array(AMBER, np.float32) / 255 * a
        for k, it in enumerate(o["items"]):
            c0, c1 = it["count"]
            if t < c0:
                continue
            v = it["value"] * ease_out_cubic(ramp(t, c0, c1))
            s = it["fmt"].format(int(round(v)))
            if t < c1 and it["fmt"].endswith("+"):
                s = s[:-1]
            P = self.num(s)
            ai = ease_in_out(ramp(t, c0, c0 + 0.3)) * env
            yi = y + 18 + k * 168
            comp(img, P, int(x) - 6, yi, ai)
            U = self.units[k]
            fin = self.num(it["fmt"].format(it["value"]))
            comp(img, U, int(x) + fin.tw + 14, yi + P.th - U.th - 30, ai)
        yl = y + 18 + len(o["items"]) * 168 + 14
        a_l = ease_in_out(ramp(tau, 0.6, 1.2)) * env
        comp(img, self.label, int(x), yl, a_l)
        comp(img, self.note, int(x), yl + 50, a_l)


class Bars:
    def __init__(self, o):
        self.o = o
        self.title = tpatch(o["title"], sans("Regular", 34), tracking=1, shadows=[(0, 2, 3, 0.6), (0, 2, 10, 0.55)])
        self.big = tpatch(o["big"], sans("Light", 150), shadows=[(0, 3, 10, 0.5)])
        self.labels = [tpatch(b[0], sans("Regular", 30), shadows=[(0, 2, 3, 0.6), (0, 2, 8, 0.55)]) for b in o["bars"]]
        self.vals = [tpatch(b[2], sans("Medium", 28), shadows=[(0, 2, 3, 0.6), (0, 2, 8, 0.55)]) for b in o["bars"]]
        self.note = tpatch(o["note"], sans("Regular", 22), fill=(225, 230, 236, 220), shadows=[(0, 1, 2, 0.6), (0, 1, 6, 0.5)])
        self.box = soft_box(720, 480, alpha=0.62, blur=70)
        self.cols = [np.array([196, 208, 222], np.float32) / 255, np.array([236, 112, 74], np.float32) / 255]

    def draw(self, img, t):
        o = self.o
        if not (o["t0"] <= t < o["t1"]):
            return
        tau = t - o["t0"]
        D = o["t1"] - o["t0"]
        env = ease_in_out(ramp(tau, 0, 0.5)) * (1 - ease_in_out(ramp(tau, D - 0.5, D)))
        x = int(o["x"] + 24 * (1 - ease_out_cubic(ramp(tau, 0, 0.7))))
        y = o["y"]
        comp(img, self.box, x - 40, y - 30, env)
        comp(img, self.title, x, y, env)
        comp(img, self.big, x - 6, y + 34, ease_in_out(ramp(tau, 0.2, 0.8)) * env)
        L = 440
        for k, (lab, val, txt) in enumerate(o["bars"]):
            yr = y + 250 + k * 70
            ak = ease_in_out(ramp(tau, 0.5 + 0.3 * k, 0.9 + 0.3 * k)) * env
            comp(img, self.labels[k], x, yr, ak)
            g = ease_out_cubic(ramp(tau, 0.7 + 0.35 * k, 1.8 + 0.35 * k))
            bl = int(L * val / 3.8 * g)
            by = yr + 14
            if bl > 1:
                reg = img[by:by + 18, x + 150:x + 150 + bl]
                reg *= (1 - 0.92 * ak)
                reg += self.cols[k] * 0.92 * ak
            comp(img, self.vals[k], x + 150 + bl + 14, yr + 2, ak * ease_in_out(ramp(g, 0.6, 1.0)))
        comp(img, self.note, x, y + 250 + 2 * 70 + 16, ease_in_out(ramp(tau, 1.0, 1.6)) * env)


class Anno:
    """Callout pinned to a point of a photo plate (follows its Ken Burns move)."""

    def __init__(self, shot, o):
        self.s, self.o = shot, o
        with Image.open(shot["path"]) as im:
            self.aspect = im.size[0] / im.size[1]
        f1, f2 = sans("Medium", 34), sans("Regular", 26)
        self.l1 = tpatch(o["lines"][0], f1, tracking=2, shadows=[(0, 2, 6, 0.7)])
        self.l2 = tpatch(o["lines"][1], f2, fill=(225, 232, 238, 255), tracking=1, shadows=[(0, 2, 6, 0.7)])

    def draw(self, img, t):
        o = self.o
        if not (o["t0"] <= t < o["t1"]):
            return
        tau = t - o["t0"]
        D = o["t1"] - o["t0"]
        env = 1 - ease_in_out(ramp(tau, D - 0.5, D))
        x0, y0, w, h = kb_rect_norm(self.s, t, self.aspect)
        px = (o["pt"][0] - x0) / w * W
        py = (o["pt"][1] - y0) / h * H
        k = ease_in_out(ramp(tau, 0.1, 0.8))
        ex, ey = px + o["dx"] * k, py + o["dy"] * k
        hx = ex + 70 * ease_in_out(ramp(tau, 0.7, 1.0))
        # draw lines at 2x for anti-aliasing
        bx0, by0 = int(min(px, ex) - 20), int(min(py, ey) - 20)
        bx1, by1 = int(max(px, hx) + 20), int(max(py, ey) + 20)
        ss = 2
        im = Image.new("RGBA", ((bx1 - bx0) * ss, (by1 - by0) * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        col = (255, 255, 255, int(235 * env))
        P = lambda X, Y: ((X - bx0) * ss, (Y - by0) * ss)  # noqa: E731
        r = 9 * ease_out_cubic(ramp(tau, 0.0, 0.4))
        if r > 0.5:
            d.ellipse([P(px - r, py - r), P(px + r, py + r)], outline=col, width=2 * ss)
            d.ellipse([P(px - 2.5, py - 2.5), P(px + 2.5, py + 2.5)], fill=col)
        if k > 0.01:
            d.line([P(px + (o["dx"] * 0.06), py + (o["dy"] * 0.06)), P(ex, ey)], fill=col, width=2 * ss)
        if hx > ex + 1:
            d.line([P(ex, ey), P(hx, ey)], fill=col, width=2 * ss)
        im = im.resize((bx1 - bx0, by1 - by0), Image.LANCZOS)
        comp(img, Patch(im), bx0, by0, 1.0)
        a = ease_in_out(ramp(tau, 0.8, 1.4)) * env
        comp(img, self.l1, int(ex + 86), int(ey - self.l1.th + 4), a)
        comp(img, self.l2, int(ex + 88), int(ey + 10), a)


class Credits:
    def __init__(self, o):
        self.o = o
        self.img = self.build()
        self.P = Patch(self.img)
        # page fades in with its top at y_start, rolls at an integer px/frame (judder-free) until the
        # last line reaches y_stop_bottom, fades, then the closing card takes over
        self.y_start, self.y_stop_bottom = 150, 830
        self.f0 = int(round((o["t0"] + 0.4) * FPS))
        dist = max(0, self.P.h - (self.y_stop_bottom - self.y_start))
        avail = int((o["t1"] - o["t0"] - 0.4 - 7.0) * FPS)
        self.speed = max(1, math.ceil(dist / avail))
        self.f_end = self.f0 + math.ceil(dist / self.speed)
        self.final = tpatch("感谢观看", serif("Medium", 54), tracking=24, shadows=[(0, 2, 10, 0.5)])
        self.final_en = tpatch("THANK YOU FOR WATCHING", latin("Regular", 20), tracking=10, shadows=[(0, 1, 6, 0.5)])

    def build(self):
        Wc = 1500
        hf = sans("Regular", 24)
        bf = sans("Regular", 30)
        sf_ = sans("Light", 26)
        rows = []  # (kind, payload)

        def head(s):
            rows.append(("gap", 54))
            rows.append(("text", (s, sans("Regular", 24), (214, 224, 234, 255), 8)))
            rows.append(("gap", 18))

        def line(s, f=bf, col=WHITE, trk=1):
            rows.append(("text", (s, f, col, trk)))
            rows.append(("gap", 12))

        rows.append(("text", ("北极 · 冰封王国", serif("SemiBold", 64), WHITE, 18)))
        rows.append(("gap", 14))
        rows.append(("text", ("ARCTIC · KINGDOM OF ICE", latin("Light", 24), (220, 228, 236, 255), 10)))
        head("旁白")
        line("Kokoro-82M v1.1-zh 合成语音（Apache-2.0）· sherpa-onnx")
        head("原创配乐 · 声音设计")
        line("程序化作曲与合成 · FluidSynth · MuseScore General 音色库（MIT）")
        head("航拍与夜空影像 · NASA（公共领域）")
        line("NASA 戈达德航天中心 · Operation IceBridge 冰桥行动")
        line("NASA ARCSIX 北极机载科考 · 格陵兰")
        line("极光摄影  NASA/Joy Ng  ·  NASA/Chris Pirner")
        head("国际空间站航天员摄影 · NASA（公共领域）")
        line("ISS046-E-15599  ·  ISS072-E-188141  ·  ISS072-E-451060")
        line("NASA 约翰逊航天中心 地球科学与遥感部", f=sf_)
        head("野生动物摄影 · iNaturalist（CC0 / CC BY）")
        rows.append(("people", None))
        head("数据与参考")
        line("NOAA/NSIDC 海冰密集度气候数据记录 CDR 第4版（Meier 等, 2021）")
        line("Natural Earth 地图数据（公共领域）")
        line("NASA GRACE/GRACE-FO · Rantanen 等 2022 · Durner 等 2011 · Pagano 等 2012 · George 等 1999", f=sf_)
        head("字体")
        line("Noto Sans CJK · Noto Serif CJK · Inter（SIL OFL 1.1）")
        rows.append(("gap", 60))
        line("本片以 CC BY 4.0 许可发布", f=sans("Regular", 28), col=(225, 232, 240, 255))
        line("全部素材均来自公共领域或 CC0 / CC BY 许可，完整署名见视频说明", f=sf_, col=(210, 218, 228, 255))

        # photographers, two columns
        used = sorted({s["key"] for s in SHOTS if s["kind"] == "photo" and s["key"] in PICKS})
        ppl = {}
        for k in used:
            pk = PICKS[k]
            nm = pk.get("name") or pk["login"]
            lic = {"CC0": "CC0", "CC-BY": "CC BY"}.get(pk["license"], pk["license"])
            ppl.setdefault((nm, pk["login"]), set()).add(lic)
        people = sorted(ppl.items(), key=lambda kv: kv[0][0].lower())
        pf = sans("Regular", 27)
        lf = sans("Light", 22)
        # measure
        heights = []
        for kind, pl in rows:
            if kind == "gap":
                heights.append(pl)
            elif kind == "text":
                heights.append(gfx.text_size(pl[0], pl[1], pl[3])[1])
            else:
                heights.append(((len(people) + 1) // 2) * 46)
        Hc = sum(heights) + 40
        img = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
        y = 0
        for (kind, pl), hgt in zip(rows, heights):
            if kind == "text":
                s, f, col, trk = pl
                tw, th = gfx.text_size(s, f, trk)
                im, ox, oy, _, _ = text_img(s, f, fill=col, tracking=trk, shadows=[(0, 2, 6, 0.55)])
                img.alpha_composite(im, (int(Wc / 2 - tw / 2 - ox), int(y - oy)))
            elif kind == "people":
                half = (len(people) + 1) // 2
                for idx, ((nm, login), lics) in enumerate(people):
                    col_i, row_i = idx // half, idx % half
                    s = nm if nm == login else f"{nm} ({login})"
                    lic = " · ".join(sorted(lics))
                    im, ox, oy, tw, th = text_img(s, pf, shadows=[(0, 2, 6, 0.55)])
                    im2, ox2, oy2, tw2, th2 = text_img(lic, lf, fill=(200, 212, 224, 230), shadows=[(0, 2, 6, 0.55)])
                    yy = y + row_i * 46
                    if col_i == 0:  # right-aligned to the centre gutter
                        xr = Wc / 2 - 30
                        img.alpha_composite(im2, (int(xr - tw2 - ox2), int(yy + 5 - oy2)))
                        img.alpha_composite(im, (int(xr - tw2 - 14 - tw - ox), int(yy - oy)))
                    else:
                        xl = Wc / 2 + 30
                        img.alpha_composite(im, (int(xl - ox), int(yy - oy)))
                        img.alpha_composite(im2, (int(xl + tw + 14 - ox2), int(yy + 5 - oy2)))
            y += hgt
        return img

    def draw(self, img, t):
        o = self.o
        if not (o["t0"] <= t < o["t1"]):
            return
        f = int(round(t * FPS))
        if f < self.f_end + 24:
            k = max(0, min(f, self.f_end) - self.f0)
            y = self.y_start - k * self.speed
            a = ease_in_out(ramp(t, o["t0"], o["t0"] + 1.0)) * (1 - ease_in_out(ramp(f, self.f_end - 6, self.f_end + 24)))
            comp(img, self.P, int(W / 2 - self.P.w / 2), int(y), a)
        tf = (self.f_end + 30) / FPS
        a = ease_in_out(ramp(t, tf, tf + 1.2))
        if a > 0:
            comp(img, self.final, int(W / 2 - self.final.tw / 2), 470, a)
            comp(img, self.final_en, int(W / 2 - self.final_en.tw / 2), 470 + self.final.th + 22, a)

    def dim(self, t):
        o = self.o
        if not (o["t0"] - 0.6 <= t < o["t1"]):
            return 0.0
        return o.get("dim", 0.5) * ease_in_out(ramp(t, o["t0"] - 0.6, o["t0"] + 0.6))


class Fade:
    def __init__(self, o):
        self.o = o

    def gain(self, t):
        o = self.o
        if o["mode"] == "in":
            if t >= o["t1"]:
                return 1.0
            return ease_in_out(ramp(t, o.get("start", o["t0"]), o["t1"]))
        if t < o["t0"]:
            return 1.0
        return 1 - ease_in_out(ramp(t, o["t0"], o["t1"]))


def build_overlays():
    over, dims, fades = [], [], []
    for o in EDL["overlays"]:
        ty = o["type"]
        if ty == "title":
            x = Title(o)
            over.append(x)
            dims.append(x)
        elif ty == "end_title":
            over.append(Title(o, calm=True))
        elif ty == "chapter":
            x = Chapter(o)
            over.append(x)
            dims.append(x)
        elif ty == "lower_third":
            over.append(LowerThird(o))
        elif ty == "stat":
            over.append(Stat(o))
        elif ty == "bars":
            over.append(Bars(o))
        elif ty == "credits":
            x = Credits(o)
            over.append(x)
            dims.append(x)
        elif ty == "fade":
            fades.append(Fade(o))
    for s in SHOTS:
        if s.get("anno"):
            over.append(Anno(s, s["anno"]))
    over.append(Subtitles())
    return over, dims, fades


# ------------------------------------------------------------------ render
class Renderer:
    def __init__(self):
        self.plates = Plates()
        self.over, self.dims, self.fades = build_overlays()

    def frame(self, f):
        t = f / FPS
        img, s = base_frame(self.plates, f)
        dim = sum(d.dim(t) for d in self.dims)
        if dim > 0:
            img *= (1 - min(dim, 0.8))
        v = s.get("vignette", 1.0)
        if v >= 0.999:
            cv2.multiply(img, VIG3, dst=img)
        elif v > 0:
            cv2.multiply(img, 1.0 - v * (1.0 - VIG3), dst=img)
        gr = 0.010 * s.get("grain", 1.0)
        if gr > 0:
            img += GRAIN[f % len(GRAIN)] * gr
        for o in self.over:
            o.draw(img, t)
        g = 1.0
        for fd in self.fades:
            g *= fd.gain(t)
        if g < 0.999:
            img *= g
        self.plates.gc(t)
        return cv2.convertScaleAbs(cv2.max(img, 0.0), alpha=255.0)

    def close(self):
        self.plates.close()


ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-tune", "film",
       "-x264-params", "keyint=48:min-keyint=12:aq-mode=3",
       "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]


def render_chunk(f0, f1, out):
    R = Renderer()
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p",
           "-threads", "2"] + ENC + [out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    import time
    t_start = time.time()
    for f in range(f0, f1):
        p.stdin.write(R.frame(f).tobytes())
        if (f - f0) % 120 == 0:
            el = time.time() - t_start
            print(f"[{os.path.basename(out)}] {f - f0}/{f1 - f0} frames {el:.0f}s", flush=True)
    p.stdin.close()
    p.wait()
    R.close()
    print(f"[{os.path.basename(out)}] done in {time.time() - t_start:.0f}s", flush=True)


def main():
    mode = sys.argv[1]
    if mode == "still":
        ts = [float(x) for x in sys.argv[2].split(",")]
        outd = sys.argv[3]
        os.makedirs(outd, exist_ok=True)
        R = Renderer()
        for t in ts:
            f = int(round(t * FPS))
            fr = R.frame(f)
            Image.fromarray(fr).save(os.path.join(outd, f"f_{t:07.2f}.jpg"), quality=90)
        R.close()
    elif mode == "chunk":
        render_chunk(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
    elif mode == "cues":
        for c in build_cues():
            print(f"{c['t0']:8.2f} {c['t1']:8.2f}  {c['text']}")
    elif mode == "srt":
        def stamp(x):
            ms = int(round(x * 1000))
            h, ms = divmod(ms, 3600000)
            mi, ms = divmod(ms, 60000)
            se, ms = divmod(ms, 1000)
            return f"{h:02d}:{mi:02d}:{se:02d},{ms:03d}"

        with open(sys.argv[2], "w", encoding="utf-8") as fh:
            for i, c in enumerate(build_cues(), 1):
                fh.write(f"{i}\n{stamp(c['t0'])} --> {stamp(c['t1'])}\n{c['text']}\n\n")
        print("wrote", sys.argv[2])
    elif mode == "all":
        out = sys.argv[2]
        jobs = int(sys.argv[3]) if len(sys.argv) > 3 else 4
        step = 480
        chunks = [(a, min(a + step, NFR)) for a in range(0, NFR, step)]
        cd = "work/build/chunks"
        os.makedirs(cd, exist_ok=True)
        procs = []
        pending = list(enumerate(chunks))
        files = [f"{cd}/c{k:03d}.mp4" for k in range(len(chunks))]
        logs = open(f"{cd}/render.log", "a")
        while pending or procs:
            while pending and len(procs) < jobs:
                k, (a, b) = pending.pop(0)
                if os.path.exists(files[k]) and os.path.exists(files[k] + ".ok"):
                    continue
                procs.append((k, subprocess.Popen([sys.executable, __file__, "chunk", str(a), str(b), files[k]],
                                                   stdout=logs, stderr=subprocess.STDOUT)))
            for k, p in list(procs):
                if p.poll() is not None:
                    procs.remove((k, p))
                    if p.returncode != 0:
                        raise SystemExit(f"chunk {k} failed")
                    open(files[k] + ".ok", "w").close()
            import time
            time.sleep(1)
        with open(f"{cd}/list.txt", "w") as fh:
            for fn in files:
                fh.write(f"file '{os.path.abspath(fn)}'\n")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{cd}/list.txt",
                        "-c", "copy", out], check=True)
        print("wrote", out)


if __name__ == "__main__":
    main()
