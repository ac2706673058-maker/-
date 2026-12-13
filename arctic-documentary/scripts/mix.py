#!/usr/bin/env python3
"""Final soundtrack: narration + ducked original score + synthesized ambience and SFX.

Everything except the narration and the score is synthesized here from noise and sine
sources (no recorded sound effects are used). Master: -14 LUFS integrated, -1 dBTP.

Writes work/build/mix_final.wav (48 kHz / 24-bit stereo) and prints a short QA report.
"""
import json, os, sys
import numpy as np, soundfile as sf
from scipy import signal
from scipy.ndimage import minimum_filter1d
import pyloudnorm as pyln

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
SR = 48000
TL = json.load(open("work/build/timeline.json"))
EDL = json.load(open("work/build/edl.json"))
TOTAL = EDL["total"]
N = int(round(TOTAL * SR))
rng = np.random.default_rng(20261213)


def t2i(t):
    return int(round(t * SR))


def db(x):
    return 10 ** (x / 20.0)


def sos_bp(lo, hi, order=2):
    return signal.butter(order, [lo, hi], btype="band", fs=SR, output="sos")


def lp(x, fc, order=2):
    return signal.sosfilt(signal.butter(order, fc, btype="low", fs=SR, output="sos"), x, axis=0)


def hp(x, fc, order=2):
    return signal.sosfilt(signal.butter(order, fc, btype="high", fs=SR, output="sos"), x, axis=0)


def bp(x, lo, hi, order=2):
    return signal.sosfilt(sos_bp(lo, hi, order), x, axis=0)


def white(n):
    return rng.standard_normal(n).astype(np.float32)


def pink(n):
    # Paul Kellet's refined pink filter
    b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
    a = [1, -2.494956002, 2.017265875, -0.522189400]
    return (signal.lfilter(b, a, white(n)) * 4.0).astype(np.float32)


def brown(n):
    x = np.cumsum(white(n)) * 0.02
    return hp(x, 20).astype(np.float32)


def smooth_rand(n, rate_hz, seed_scale=1.0):
    """Smooth random control signal in ~[0,1] varying at about rate_hz."""
    k = max(4, int(n / SR * rate_hz) + 4)
    pts = rng.random(k)
    x = np.linspace(0, k - 3, n, endpoint=False)
    i = np.floor(x).astype(int)
    f = x - i
    p0, p1, p2, p3 = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
    # Catmull-Rom
    y = 0.5 * ((2 * p1) + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f + (-p0 + 3 * p1 - 3 * p2 + p3) * f ** 3)
    return np.clip(y, 0, 1).astype(np.float32)


def fade(x, a=0.01, b=0.01):
    n = len(x)
    na, nb = min(n, int(a * SR)), min(n, int(b * SR))
    if na:
        x[:na] *= np.linspace(0, 1, na, dtype=np.float32)[:, None] if x.ndim == 2 else np.linspace(0, 1, na, dtype=np.float32)
    if nb:
        x[n - nb:] *= np.linspace(1, 0, nb, dtype=np.float32)[:, None] if x.ndim == 2 else np.linspace(1, 0, nb, dtype=np.float32)
    return x


def pan(x, p):
    """mono -> stereo, constant power, p in [-1, 1] (scalar or per-sample array)."""
    ang = (np.asarray(p) + 1) * np.pi / 4
    return np.stack([x * np.cos(ang), x * np.sin(ang)], axis=1).astype(np.float32)


def stereo(xl, xr=None):
    return np.stack([xl, xl if xr is None else xr], axis=1).astype(np.float32)


def norm_peak(x, peak=1.0):
    m = np.max(np.abs(x)) + 1e-9
    return (x * (peak / m)).astype(np.float32)


def stft_sweep(x, fc_of_t, bw_oct=0.9):
    """Time-varying band-pass via STFT masking. fc_of_t(times) -> centre freq (Hz)."""
    nper = 1024
    f, tt, Z = signal.stft(x, fs=SR, nperseg=nper, noverlap=nper * 3 // 4)
    fc = fc_of_t(tt)
    lf = np.log2(np.maximum(f, 1.0))[:, None]
    mask = np.exp(-0.5 * ((lf - np.log2(fc)[None, :]) / (bw_oct / 2)) ** 2)
    _, y = signal.istft(Z * mask, fs=SR, nperseg=nper, noverlap=nper * 3 // 4)
    return y[: len(x)].astype(np.float32)


# ------------------------------------------------------------------ sound recipes
def boom(dur=4.5, f0=62, f1=30, body=0.55, air=0.12):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t / 0.35)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 1.25)
    bd = lp(white(n), 260, 2) * np.exp(-t / 0.16) * body * 3
    a = bp(white(n), 2500, 9000) * np.exp(-t / 0.035) * air
    x = (sub + bd + a) * (1 - np.exp(-t / 0.003))
    return fade(norm_peak(x.astype(np.float32)), 0.0, 0.3)


def whoosh(dur=1.3, lo=180, hi=3200, peak=0.62, p0=-0.6, p1=0.6):
    n = int(dur * SR)
    x = pink(n)
    tp = peak * dur

    def fc(tt):
        u = np.clip(tt / dur, 0, 1)
        up = lo * (hi / lo) ** np.clip(tt / tp, 0, 1)
        down = hi * (lo * 1.6 / hi) ** np.clip((tt - tp) / (dur - tp), 0, 1)
        return np.where(tt < tp, up, down) + 0 * u

    y = stft_sweep(x, fc, 1.1)
    t = np.arange(n) / SR
    env = np.where(t < tp, (t / tp) ** 2.2, np.exp(-((t - tp) / (0.32 * (dur - tp) + 1e-3)) ** 2))
    y = norm_peak(y * env)
    return pan(y, np.linspace(p0, p1, n))


def riser(dur=2.7):
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = stft_sweep(pink(n), lambda tt: 200 * (6000 / 200) ** np.clip(tt / dur, 0, 1), 1.0)
    tone = np.zeros(n, np.float32)
    for k, base in enumerate((110, 164.8, 220)):
        f = base * 2 ** (np.clip(t / dur, 0, 1) * 1.0)
        tone += np.sin(2 * np.pi * np.cumsum(f) / SR + k) * 0.25
    env = (t / dur) ** 2.6
    x = (norm_peak(y) * 0.8 + tone * 0.5) * env
    x = norm_peak(x)
    x[-int(0.015 * SR):] *= np.linspace(1, 0, int(0.015 * SR))
    return stereo(x)


def crack(dur=0.9, n_imp=12, low=True):
    n = int(dur * SR)
    x = np.zeros(n, np.float32)
    times = np.sort(rng.random(n_imp) ** 1.6 * dur * 0.7)
    for i, tm in enumerate(times):
        L = int(rng.uniform(0.004, 0.02) * SR)
        a = t2i(tm)
        if a + L >= n:
            continue
        f0 = rng.uniform(900, 4800)
        burst = bp(white(L), f0 / 1.4, min(f0 * 1.4, 20000), 2) * np.exp(-np.arange(L) / (L / 3))
        x[a:a + L] += burst * (1.0 - 0.6 * i / n_imp) * rng.uniform(0.5, 1.0)
    if low:
        t = np.arange(n) / SR
        f = 45 + 55 * np.exp(-t / 0.08)
        x += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.22) * 0.5
    return norm_peak(x)


def waves(dur, rate=0.45, level=1.0):
    n = int(dur * SR)
    base = lp(pink(n), 900, 2) * 0.6 + lp(brown(n), 300, 2) * 0.8
    env = np.zeros(n, np.float32)
    t = 0.0
    while t < dur:
        L = rng.uniform(0.9, 1.8)
        a, b = t2i(t), min(n, t2i(t + L))
        if b > a:
            w = np.sin(np.linspace(0, np.pi, b - a)) ** 1.5 * rng.uniform(0.5, 1.0)
            env[a:b] = np.maximum(env[a:b], w)
        t += rng.uniform(0.8, 1.0 / rate * 1.4)
    y = base * (0.25 + 0.75 * env)
    # sparse bubbles / trickles
    nb = int(dur * 3)
    for _ in range(nb):
        L = int(rng.uniform(0.02, 0.06) * SR)
        a = rng.integers(0, max(1, n - L))
        tt = np.arange(L) / SR
        f = rng.uniform(350, 1100) * (1 + 0.6 * tt / tt[-1])
        y[a:a + L] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / 0.012) * 0.06
    return norm_peak(y.astype(np.float32)) * level


def wind(dur, dark=0.0):
    n = int(dur * SR)
    out = []
    for ch in range(2):
        g1, g2, g3 = smooth_rand(n, 0.12), smooth_rand(n, 0.22), smooth_rand(n, 0.35)
        low = bp(pink(n), 70, 320, 2)
        mid = bp(pink(n), 300, 1000, 2)
        hi = bp(white(n), 1600, 4200, 2)
        y = low * (0.55 + 0.45 * g1) + mid * (0.15 + 0.6 * g2 ** 1.5) * (1 - 0.6 * dark) + hi * 0.05 * g3 ** 3 * (1 - dark)
        out.append(y)
    return norm_peak(np.stack(out, axis=1).astype(np.float32))


def whale_blow():
    dur = 2.2
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = (1 - np.exp(-t / 0.05)) * np.where(t < 0.35, 1.0, np.exp(-(t - 0.35) / 0.55))
    y = bp(pink(n), 220, 2600, 2) * env + lp(brown(n), 160) * env * 0.8 + bp(white(n), 3000, 8000) * np.exp(-t / 0.25) * 0.12
    return norm_peak(y.astype(np.float32))


def drip():
    L = int(0.25 * SR)
    t = np.arange(L) / SR
    f = 650 + 900 * (1 - np.exp(-t / 0.012))
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.045)
    y[:40] += white(40) * 0.3
    return norm_peak(y.astype(np.float32))


def tick(freq=2300, dec=0.008):
    L = int(0.05 * SR)
    t = np.arange(L) / SR
    y = np.sin(2 * np.pi * freq * t) * np.exp(-t / dec) + bp(white(L), 3000, 9000) * np.exp(-t / 0.002) * 0.3
    return norm_peak(y.astype(np.float32))


def heartbeat():
    L = int(0.7 * SR)
    t = np.arange(L) / SR
    y = np.zeros(L, np.float32)
    for off, amp in ((0.0, 1.0), (0.27, 0.7)):
        tt = np.clip(t - off, 0, None)
        on = (t >= off).astype(np.float32)
        f = 48 + 30 * np.exp(-tt / 0.03)
        y += on * np.sin(2 * np.pi * np.cumsum(f * on) / SR) * np.exp(-tt / 0.09) * amp
    y += lp(white(L), 200) * np.exp(-t / 0.05) * 0.3
    return norm_peak(y)


def calving():
    dur = 6.0
    n = int(dur * SR)
    t = np.arange(n) / SR
    rum = lp(brown(n), 140, 3) * (1 - np.exp(-t / 0.35)) * np.exp(-t / 2.4)
    rum = norm_peak(rum)
    c = np.zeros(n, np.float32)
    cr = crack(1.2, 18, low=True)
    c[: len(cr)] += cr * 0.8
    sp = np.zeros(n, np.float32)
    a = t2i(1.35)
    L = n - a
    tt = np.arange(L) / SR
    sp[a:] = bp(pink(L), 250, 4000) * (1 - np.exp(-tt / 0.03)) * np.exp(-tt / 0.9)
    sp[a:] += np.sin(2 * np.pi * np.cumsum(40 + 40 * np.exp(-tt / 0.1)) / SR) * np.exp(-tt / 0.5) * 0.8
    y = rum * 0.9 + c * 0.6 + norm_peak(sp) * 0.85
    return norm_peak(y.astype(np.float32))


def shimmer(dur):
    n = int(dur * SR)
    y = bp(white(n), 4500, 9500) * (0.3 + 0.7 * smooth_rand(n, 0.2)) * 0.5
    t = np.arange(n) / SR
    for f in (2093, 2637, 3136, 3951):
        y += np.sin(2 * np.pi * f * t + rng.random() * 6) * smooth_rand(n, 0.15) ** 2 * 0.08
    return norm_peak(y.astype(np.float32))


# ------------------------------------------------------------------ buses
dry = np.zeros((N, 2), np.float32)
send = np.zeros((N, 2), np.float32)


def place(x, t, gain_db, rev=0.25, p=0.0):
    if x.ndim == 1:
        x = pan(x, p)
    a = t2i(t)
    if a < 0:
        x = x[-a:]
        a = 0
    b = min(N, a + len(x))
    if b <= a:
        return
    g = db(gain_db)
    dry[a:b] += x[: b - a] * g
    send[a:b] += x[: b - a] * g * rev


def bed(x, t0, t1, gain_db, fi=1.5, fo=1.5, rev=0.1):
    """Place a stereo bed between t0 and t1 with fades."""
    n = t2i(t1) - t2i(t0)
    y = x[:n].copy()
    fade(y, fi, fo)
    place(y, t0, gain_db, rev)


# ---- ambience beds
W_ALL = wind(TOTAL + 2)
for t0, t1, g, fi, fo in [(0.2, 27.5, -27, 2.5, 1.8), (26.5, 33.4, -33, 0.5, 0.8), (53.6, 93.4, -31, 0.8, 1.2),
                          (93.0, 125.4, -33, 1.0, 1.0), (124.8, 128.9, -32, 0.6, 0.6), (128.4, 153.2, -36, 1.0, 1.0),
                          (152.8, 179.4, -31, 1.2, 1.0), (192.8, 203.0, -35, 0.6, 0.6), (218.4, 233.8, -37, 1.2, 1.0),
                          (248.8, 258.0, -32, 0.8, 0.5), (283.0, 289.6, -32, 0.6, 0.6), (305.0, 341.5, -34, 1.5, 4.0)]:
    a = t2i(t0)
    bed(W_ALL[a:], t0, t1, g + 3, fi, fo, rev=0.05)
for t0, t1, g in [(96.4, 100.6, -32), (113.2, 125.2, -29), (128.4, 153.2, -30), (178.8, 193.2, -28),
                  (293.2, 297.6, -31), (297.2, 305.2, -29)]:
    bed(stereo(*(waves(t1 - t0 + 0.1) for _ in range(2))), t0, t1, g + 2, 0.8, 0.8, rev=0.15)
bed(stereo(shimmer(31.0), shimmer(31.0)), 218.6, 249.2, -42, 2.5, 3.0, rev=0.4)

# ---- transitions and hits
place(riser(2.7), 23.8, -17, rev=0.3)
place(stereo(boom(5.0)), 26.5, -8, rev=0.35)
place(stereo(crack(0.5, 6, low=False)), 26.5, -20, rev=0.3)
place(whoosh(1.4, 160, 3600, 0.6, -0.7, 0.7), 32.25, -14, rev=0.3)
for tc in (54.0, 125.0, 203.0, 249.0):
    place(whoosh(1.2, 140, 2600, 0.65, 0.6, -0.6), tc - 0.78, -17, rev=0.35)
    place(stereo(boom(4.0, 50, 28, 0.35, 0.05)), tc + 0.05, -12, rev=0.45)
place(whoosh(1.0, 200, 3000, 0.6, -0.4, 0.4), 257.4, -20, rev=0.3)
place(riser(2.5), 311.0, -19, rev=0.3)
place(stereo(boom(5.5, 55, 28)), 313.5, -7, rev=0.45)
# montage cuts
for k, tc in enumerate((193.0, 195.667, 198.333, 201.0)):
    place(whoosh(0.55, 300, 4200, 0.7, -0.5 if k % 2 else 0.5, 0.5 if k % 2 else -0.5), tc - 0.38, -22, rev=0.2)
# lower thirds and graphics pop-ins
for o in EDL["overlays"]:
    if o["type"] == "lower_third":
        place(whoosh(0.5, 900, 6000, 0.55, -0.8, -0.3), o["t0"] - 0.05, -31, rev=0.25)
    if o["type"] in ("stat", "bars"):
        place(whoosh(0.6, 600, 5000, 0.5, 0.3, 0.7), o["t0"] - 0.1, -27, rev=0.25)
        for it in o.get("items", []):
            c0, c1 = it["count"]
            tt = c0
            while tt < c1:
                place(tick(2600, 0.005), tt, -36, rev=0.1, p=0.4)
                tt += 0.07 + 0.08 * (tt - c0) / (c1 - c0)
            place(tick(1800, 0.02), c1, -27, rev=0.2, p=0.4)

# ---- ice, water, life
place(stereo(crack(0.9, 14)), 10.15, -16, rev=0.35)
place(stereo(crack(0.7, 10)), 18.45, -17, rev=0.35)
place(crack(0.6, 8, low=False), 101.5, -27, rev=0.4, p=0.5)
for tb in (104.55, 105.55, 106.55, 107.55):
    place(stereo(heartbeat()), tb, -16, rev=0.05)
for tb, g in ((180.25, -15), (182.95, -17)):
    place(stereo(whale_blow()), tb, g, rev=0.35)
place(stereo(waves(1.6) * 1.0), 186.4, -22, rev=0.3)
for td in (252.95, 253.85, 254.45, 255.5, 256.15, 257.05):
    place(drip(), td, -22, rev=0.6, p=rng.uniform(-0.5, 0.5))
place(stereo(calving()), 289.7, -8, rev=0.4)

# ---- sea-ice data ticks (year counter)
T = dict(s2=1.0, s3=10.92, s4=16.26, end=25.2)
SEQ0 = 258.0


def year_at(t):
    if t < T["s2"] + 0.4:
        return 1979.0
    t_2012 = T["s3"] + 0.25
    if t < t_2012:
        k = (t - (T["s2"] + 0.4)) / (t_2012 - (T["s2"] + 0.4))
        k = 1 - (1 - k) ** 1.6
        return 1979 + 33 * k
    t_go = T["s4"] + 0.3
    if t < t_go:
        return 2012.0
    k = (t - t_go) / 2.2
    k = min(max(k, 0), 1)
    k = k * k * (3 - 2 * k)
    return 2012 + 12 * k


prev = 1979
for i in range(int(T["end"] * 200)):
    tt = i / 200
    y = int(np.floor(year_at(tt) + 1e-6))
    if y != prev:
        place(tick(2400 if y != 2012 else 1500, 0.006 if y != 2012 else 0.03), SEQ0 + tt, -33 if y != 2012 else -24,
              rev=0.15, p=0.45)
        prev = y
place(stereo(boom(3.5, 48, 30, 0.3, 0.0)), SEQ0 + T["s3"] + 0.25, -17, rev=0.4)

# ------------------------------------------------------------------ reverb for the SFX send
def hall_ir(rt60=2.3, dur=3.0, pre=0.022):
    n = int(dur * SR)
    t = np.arange(n) / SR
    irs = []
    for ch in range(2):
        e = white(n) * np.exp(-6.9 * t / rt60)
        e = lp(e, 6500, 1)
        e[: int(pre * SR)] = 0
        irs.append(e / np.sqrt(np.sum(e ** 2)))
    return np.stack(irs, axis=1)


IR = hall_ir()
wet = np.stack([signal.oaconvolve(send[:, c], IR[:, c])[:N] for c in range(2)], axis=1).astype(np.float32)
sfx = dry + wet * 0.9

# ------------------------------------------------------------------ narration
narr = np.zeros(N, np.float32)
hp80 = signal.butter(2, 80, btype="high", fs=SR, output="sos")
for n_ in TL["narration"]:
    x, sr = sf.read(f"work/build/narration/{n_['id']}.wav", dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    x = signal.resample_poly(x, SR, sr).astype(np.float32)
    x = signal.sosfilt(hp80, x).astype(np.float32)
    # level: active-speech RMS to -19 dBFS
    fr = int(0.02 * SR)
    m = len(x) // fr
    r = np.sqrt(np.mean(x[: m * fr].reshape(m, fr) ** 2, axis=1) + 1e-12)
    act = r[r > r.max() * 0.1]
    x *= db(-19) / (np.sqrt(np.mean(act ** 2)) + 1e-9)
    a = t2i(n_["start"])
    b = min(N, a + len(x))
    narr[a:b] += x[: b - a]


def compress(x, thr_db=-24, ratio=2.2, att=0.008, rel=0.12):
    fr = int(0.005 * SR)
    m = len(x) // fr + 1
    xp = np.pad(x, (0, m * fr - len(x)))
    lvl = 20 * np.log10(np.sqrt(np.mean(xp.reshape(m, fr) ** 2, axis=1)) + 1e-9)
    over = np.maximum(0, lvl - thr_db)
    gr = -over * (1 - 1 / ratio)
    sm = np.zeros_like(gr)
    aa, ar = np.exp(-0.005 / att), np.exp(-0.005 / rel)
    g = 0.0
    for i, v in enumerate(gr):
        c = aa if v < g else ar
        g = c * g + (1 - c) * v
        sm[i] = g
    gain = np.repeat(db(sm), fr)[: len(x)]
    return (x * gain).astype(np.float32)


narr = compress(narr)

# ------------------------------------------------------------------ music, ducked under the narration
mus, msr = sf.read("work/build/music/score.wav", dtype="float32")
assert msr == SR
mus = mus[:N]
if len(mus) < N:
    mus = np.pad(mus, ((0, N - len(mus)), (0, 0)))
mus = mus * db(-1.0)

# K-weighted (BS.1770) power on a 10 ms grid, so music can be ridden relative to the narration.
KB1 = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585])
KB2 = ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])
HOP = int(0.01 * SR)


def kw_power(x):
    y = signal.lfilter(*KB1, x, axis=0)
    y = signal.lfilter(*KB2, y, axis=0)
    pw = y ** 2 if y.ndim == 1 else (y ** 2).sum(axis=1)
    m_ = len(pw) // HOP
    return pw[: m_ * HOP].reshape(m_, HOP).mean(axis=1)


def st_loud(pw, win=3.0):
    k = int(round(win / 0.01))
    return -0.691 + 10 * np.log10(np.convolve(pw, np.ones(k) / k, mode="same") + 1e-12)


from scipy.ndimage import binary_closing

npw = kw_power(narr) * 2.0  # narration sits on both channels
nfr = narr[: len(npw) * HOP].reshape(-1, HOP)
nrms = np.sqrt(np.convolve((nfr ** 2).mean(axis=1), np.ones(3) / 3, "same"))
speech = 20 * np.log10(nrms + 1e-9) > -42
LV = -0.691 + 10 * np.log10(npw[speech].mean())
# phrase envelope: bridge pauses shorter than 1.5 s, look ahead 0.3 s, attack 0.12 s, release 0.8 s
phr = binary_closing(np.pad(speech, 160), structure=np.ones(151))[160:-160]
la = 30
phr = np.concatenate([phr[la:], np.zeros(la, bool)]) | phr
env = np.zeros(len(phr), np.float32)
g = 0.0
ca, cr = np.exp(-0.01 / 0.12), np.exp(-0.01 / 0.8)
for i, v in enumerate(phr.astype(np.float32)):
    c = ca if v > g else cr
    g = c * g + (1 - c) * v
    env[i] = g
tm = np.arange(len(env)) * 0.01
free = np.full(len(env), LV + 0.5, np.float32)
for t0, t1, rel in [(26.5, 33.0, 3.0), (193.0, 203.0, 2.0), (313.5, 319.0, 3.0), (319.0, 344.0, -1.5)]:
    w = np.clip(np.minimum((tm - t0 + 0.8) / 0.8, (t1 + 0.8 - tm) / 0.8), 0, 1)
    free = free * (1 - w) + (LV + rel) * w
cap = env * (LV - 10.0) + (1 - env) * free
Lm = st_loud(kw_power(mus[: len(env) * HOP]))
gdb = np.minimum(0.0, cap - Lm)
gdb = np.convolve(np.pad(gdb, 5, mode="edge"), np.ones(11) / 11, "valid")
mg = np.interp(np.arange(N) / SR, tm + 0.005, db(gdb)).astype(np.float32)
mus = mus * mg[:, None]
print(f"narration speech loudness {LV:.1f} LUFS (pre-master); music ride min {gdb.min():.1f} dB")

# ------------------------------------------------------------------ master
mix = mus + stereo(narr) + sfx
# fade at the very end
nfade = t2i(1.6)
mix[-nfade:] *= np.linspace(1, 0, nfade, dtype=np.float32)[:, None]
meter = pyln.Meter(SR)
L0 = meter.integrated_loudness(mix.astype(np.float64))
mix *= db(-14.0 - L0)


def true_peak_limit(x, ceil_db=-1.0, iters=3):
    ceil = db(ceil_db)
    for _ in range(iters):
        up = signal.resample_poly(x, 4, 1, axis=0)
        pk = np.abs(up).max(axis=1)
        pk = pk[: (len(pk) // 4) * 4].reshape(-1, 4).max(axis=1)
        pk = np.pad(pk, (0, len(x) - len(pk)), constant_values=pk[-1] if len(pk) else 0)
        need = np.minimum(1.0, ceil * 0.985 / np.maximum(pk, 1e-9))
        if need.min() >= 0.999:
            break
        gmin = minimum_filter1d(need, size=241, mode="nearest")
        a = np.exp(-1.0 / (0.06 * SR))
        sm = signal.lfilter([1 - a], [1, -a], gmin - 1.0) + 1.0
        x = x * np.minimum(sm, gmin)[:, None]
    return np.clip(x, -ceil, ceil)


g_total = db(-14.0 - L0)
for it in range(6):
    lim = true_peak_limit(mix.astype(np.float32))
    L1 = meter.integrated_loudness(lim.astype(np.float64))
    if abs(L1 + 14.0) < 0.05 or it == 5:
        break
    mix *= db(-14.0 - L1)
    g_total *= db(-14.0 - L1)
mix = lim
up = signal.resample_poly(mix, 4, 1, axis=0)
tp = 20 * np.log10(np.abs(up).max() + 1e-12)
sf.write("work/build/mix_final.wav", mix, SR, subtype="PCM_24")
os.makedirs("work/build/stems", exist_ok=True)
sf.write("work/build/stems/narr.wav", narr * g_total, SR, subtype="FLOAT")
sf.write("work/build/stems/music.wav", mus * g_total, SR, subtype="FLOAT")
sf.write("work/build/stems/sfx.wav", sfx * g_total, SR, subtype="FLOAT")
print(f"loudness before {L0:.2f} LUFS -> final {L1:.2f} LUFS, true peak {tp:.2f} dBTP")
for a in range(0, int(TOTAL), 15):
    seg = mix[t2i(a):t2i(min(TOTAL, a + 15))]
    print(f"  {a:3d}-{a + 15:3d}s  rms {20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9):6.1f} dBFS")
