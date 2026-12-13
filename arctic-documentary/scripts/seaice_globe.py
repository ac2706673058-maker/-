"""Sea-ice decline sequence: September ice concentration 1979-2024 (NOAA/NSIDC CDR v4) on a polar globe,
with a year counter, a progressive line chart, the 2012 record low and the 1979-1988 median ice edge.

usage: seaice_globe.py <earth_tex.png> <seaice_dir> <extent.json> <out.mp4|still:T:out.jpg> [timing.json]
"""
import glob, json, math, os, re, subprocess, sys
import numpy as np, cv2, h5py
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gfx, globe
from gfx import W, H, FPS

# ---------------------------------------------------------------- timing (seconds from sequence start)
T = dict(s2=1.0, s3=10.92, s4=16.26, end=25.2)


def load_conc(d):
    files = sorted(glob.glob(f"{d}/seaice_conc_monthly_nh_????09_*.nc"))
    years, grids = [], []
    for f in files:
        y = int(re.search(r"_nh_(\d{4})09_", f).group(1))
        c = h5py.File(f, "r")["cdr_seaice_conc_monthly"][0].astype(np.float32)
        c = np.where((c == 251) | ((c > 100) & (c < 251)), 100.0, np.where(c > 100, 0.0, c)) / 100.0  # 251 / 101-104: pole hole
        years.append(y); grids.append(c)
    return np.array(years), np.stack(grids)


A_E, E_E, PHC = 6378273.0, 0.081816153, math.radians(70.0)


def polar_stereo_idx(lat, lon):
    """lat/lon (deg arrays) -> fractional (col, row) in the NSIDC 25 km NH grid (304 x 448)."""
    p = np.deg2rad(np.clip(lat, 1, 90)); l = np.deg2rad(lon)
    m = lambda q: np.cos(q) / np.sqrt(1 - E_E**2 * np.sin(q)**2)
    t = lambda q: np.tan(np.pi / 4 - q / 2) / ((1 - E_E * np.sin(q)) / (1 + E_E * np.sin(q)))**(E_E / 2)
    rho = A_E * m(PHC) * t(p) / t(PHC)
    lam0 = math.radians(-45)
    x, y = rho * np.sin(l - lam0), -rho * np.cos(l - lam0)
    return ((x / 1000 + 3850) / 25 - 0.5).astype(np.float32), ((5850 - y / 1000) / 25 - 0.5).astype(np.float32)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def year_at(t):
    """Displayed (fractional) year as a function of time."""
    if t < T["s2"] + 0.4:
        return 1979.0
    t_2012 = T["s3"] + 0.25
    if t < t_2012:
        k = (t - (T["s2"] + 0.4)) / (t_2012 - (T["s2"] + 0.4))
        k = 1 - (1 - k) ** 1.6          # decelerate into 2012
        return 1979 + 33 * k
    t_go = T["s4"] + 0.3
    if t < t_go:
        return 2012.0
    k = gfx.ease_in_out(gfx.ramp(t, t_go, t_go + 2.2))
    return 2012 + 12 * k


class Seq:
    def __init__(self, tex_path, sdir, ext_json):
        self.tex = globe.texture(tex_path)
        # data-viz base: darker, cooler, desaturated land; deep ocean
        g = self.tex.mean(-1, keepdims=True)
        base = self.tex * 0.45 + g * 0.55
        base = base * np.array([0.78, 0.86, 1.0], np.float32) * 0.80
        lm = cv2.imread(tex_path.replace(".png", "_landmask.png"), cv2.IMREAD_GRAYSCALE)
        if lm is not None:
            land = cv2.GaussianBlur(lm.astype(np.float32) / 255.0, (0, 0), 1.5)[..., None]
            base = base * (1 - 0.42 * land)          # darker land so the sea ice reads clearly
        self.base = base.astype(np.float32)
        self.years, self.conc = load_conc(sdir)
        ext = json.load(open(ext_json))
        self.sep = {int(k[:4]): v for k, v in ext.items() if k.endswith("09")}
        # 1979-1988 median ice edge (ice in >= half of the years)
        early = self.conc[(self.years >= 1979) & (self.years <= 1988)]
        self.med80 = ((early >= 0.15).mean(0) >= 0.5).astype(np.float32)
        yrs = np.array(sorted(self.sep)); vals = np.array([self.sep[y] for y in yrs])
        self.trend = np.polyfit(yrs, vals, 1)
        avg = lambda y0, y1: np.mean([self.sep[y] for y in range(y0, y1 + 1)])
        self.a80, self.a15 = avg(1979, 1988), avg(2015, 2024)
        self.f = dict(
            year=gfx.font("sans", "Thin", 150), title=gfx.font("sans", "Medium", 30), unit=gfx.font("sans", "Light", 19),
            axis=gfx.font("sans", "Light", 18), tag=gfx.font("sans", "Medium", 24), small=gfx.font("sans", "Regular", 17),
            big=gfx.font("sans", "Light", 96), cap=gfx.font("sans", "Regular", 21), src=gfx.font("sans", "Light", 15))

    def ice_field(self, yf):
        i0 = int(np.clip(math.floor(yf) - self.years[0], 0, len(self.years) - 1))
        i1 = min(i0 + 1, len(self.years) - 1)
        fr = float(np.clip(yf - math.floor(yf), 0, 1))
        return self.conc[i0] * (1 - fr) + self.conc[i1] * fr

    def frame(self, t):
        yf = year_at(t)
        lat0, lon0 = 90.0, -45 + 6 * (t / T["end"])
        R = 1240 * (1 + 0.035 * gfx.ease_in_out(t / T["end"]))
        cx, cy = 700, 560
        lat, lon, z, inside = globe.inverse(lat0, lon0, R, cx, cy)
        th, tw = self.base.shape[:2]
        mx = ((lon + 180) / 360 * tw - 0.5).astype(np.float32)
        my = ((90 - lat) / 180 * th - 0.5).astype(np.float32)
        col = cv2.remap(self.base, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
        gi, gj = polar_stereo_idx(lat, lon)
        c = cv2.remap(self.ice_field(yf), gi, gj, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        c = cv2.GaussianBlur(c, (0, 0), 1.6)
        a = smoothstep(0.12, 0.75, c)[..., None] * 0.96
        ice = np.array([0.90, 0.95, 1.0], np.float32) * (0.80 + 0.20 * c[..., None])
        col = col * (1 - a) + ice * a
        # shading + atmosphere
        xs, ys = globe.grid()
        u, v = (xs - cx) / R, (cy - ys) / R
        L = np.array([-0.35, 0.45, 0.82], np.float32); L /= np.linalg.norm(L)
        ndl = np.clip(u * L[0] + v * L[1] + z * L[2], 0, 1)
        img = col * (0.45 + 0.65 * ndl ** 0.7)[..., None]
        rim = np.clip(1 - z, 0, 1) ** 2.2
        atm = np.array([0.35, 0.62, 1.0], np.float32)
        img = img * (1 - 0.5 * rim[..., None]) + atm * (0.5 * rim)[..., None]
        r = np.sqrt(u * u + v * v)
        sky = globe.stars()[200:200 + H, 300:300 + W] * 0.8
        glow = np.exp(-np.maximum(r - 1, 0) / 0.045) * (r > 1)
        outside = sky + atm * (glow * 0.75)[..., None]
        edge = np.clip((1 - r) * R + 0.5, 0, 1)[..., None]
        out = np.where(inside[..., None], img, outside) * edge + outside * (1 - edge)
        out = out.astype(np.float32)
        # right-hand panel darkening
        ramp = np.clip((xs[0] - 1120) / 380, 0, 1) ** 1.5
        out *= (1 - 0.80 * ramp)[None, :, None]
        out += (np.array([0.01, 0.025, 0.05], np.float32) * ramp[:, None])[None]
        # 1979-1988 median edge (orange dashed), drawn later in s4
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ea = gfx.ease_in_out(gfx.ramp(t, T["s4"] + 2.6, T["s4"] + 3.6))
        if ea > 0:
            mfield = cv2.remap(self.med80, gi, gj, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            mfield = cv2.GaussianBlur(mfield, (0, 0), 2.0)
            mask = ((mfield >= 0.5) & inside).astype(np.uint8)
            cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            canvas = np.zeros((H * 2, W * 2, 4), np.uint8)
            for cn in cnts:
                if len(cn) < 120:
                    continue
                pts = cn[:, 0, :].astype(np.float32)
                kk = np.exp(-0.5 * (np.arange(-18, 19) / 6.0) ** 2); kk /= kk.sum()
                pad = np.concatenate([pts[-18:], pts, pts[:18]])
                pts = np.stack([np.convolve(pad[:, 0], kk, "valid"), np.convolve(pad[:, 1], kk, "valid")], 1)
                nvis = int(len(pts) * ea)
                for k in range(0, nvis - 6, 12):
                    p1 = tuple(np.round(pts[k] * 2 * 16).astype(int)); p2 = tuple(np.round(pts[k + 6] * 2 * 16).astype(int))
                    cv2.line(canvas, p1, p2, (255, 160, 64, 255), 5, cv2.LINE_AA, shift=4)
            cimg = Image.fromarray(cv2.resize(canvas, (W, H), interpolation=cv2.INTER_AREA), "RGBA")
            gfx.over(out, gfx.gaussian_glow(cimg, 3, 1.2), 0.5)
            gfx.over(out, cimg, 1.0)
        self.panel(ov, t, yf)
        gfx.over(out, ov)
        return out

    def panel(self, ov, t, yf):
        f = self.f
        d = ImageDraw.Draw(ov)
        pa = gfx.ease_out_cubic(gfx.ramp(t, 0.2, 1.2))
        X0 = 1318
        A = lambda al: int(255 * al * pa)
        gfx.draw_text(ov, (X0, 150), "北极9月海冰范围", f["title"], fill=(235, 245, 255, A(1)), tracking=4)
        gfx.draw_text(ov, (X0, 196), "SEPTEMBER ARCTIC SEA-ICE EXTENT", f["src"], fill=(170, 200, 225, A(0.9)), tracking=3)
        ys = str(int(round(yf))) if abs(yf - round(yf)) < 0.5 else str(int(yf))
        ys = str(int(math.floor(yf + 1e-6)))
        hi = 1 if ys == "2012" and T["s3"] < t < T["s4"] + 0.3 else 0
        ycol = (255, 140, 110, A(1)) if hi else (240, 248, 255, A(1))
        gfx.draw_text(ov, (X0 - 8, 222), ys, f["year"], fill=ycol, tracking=6, shadow=(0, 3, 8, 0.5))
        # chart
        cx0, cx1, cy0, cy1 = X0 + 46, 1836, 470, 780
        vmax = 9.0
        X = lambda y: cx0 + (y - 1979) / (2024 - 1979) * (cx1 - cx0)
        Y = lambda v: cy1 - v / vmax * (cy1 - cy0)
        for v in (2, 4, 6, 8):
            d.line([(cx0, Y(v)), (cx1, Y(v))], fill=(150, 190, 220, A(0.22)), width=1)
            gfx.draw_text(ov, (cx0 - 12, Y(v)), str(v), f["axis"], fill=(170, 200, 225, A(0.8)), anchor="rm")
        d.line([(cx0, cy1), (cx1, cy1)], fill=(170, 200, 225, A(0.55)), width=2)
        for y in (1980, 1990, 2000, 2010, 2020):
            d.line([(X(y), cy1), (X(y), cy1 + 7)], fill=(170, 200, 225, A(0.55)), width=2)
            gfx.draw_text(ov, (X(y), cy1 + 14), str(y), f["axis"], fill=(170, 200, 225, A(0.8)), anchor="mt")
        gfx.draw_text(ov, (cx0 - 46, cy0 - 40), "百万平方公里", f["unit"], fill=(170, 200, 225, A(0.85)))
        # progressive data line
        yrs = [y for y in sorted(self.sep) if y <= yf]
        pts = [(X(y), Y(self.sep[y])) for y in yrs]
        if yrs and yrs[-1] < 2024 and yf > yrs[-1]:
            y1 = yrs[-1] + 1
            fr = yf - yrs[-1]
            v = self.sep[yrs[-1]] * (1 - fr) + self.sep[y1] * fr
            pts.append((X(yrs[-1] + fr), Y(v)))
        # trend line (appears with "平均每10年减少约12%")
        ta = gfx.ease_in_out(gfx.ramp(t, T["s2"] + 5.6, T["s2"] + 6.6))
        if ta > 0:
            b, a0 = self.trend
            yl = max(1979.0, min(yf, 2024.0))
            n = 40
            for k in range(n):
                ya, yb = 1979 + (yl - 1979) * k / n, 1979 + (yl - 1979) * (k + 0.55) / n
                d.line([(X(ya), Y(a0 + b * ya)), (X(yb), Y(a0 + b * yb))], fill=(255, 190, 120, int(200 * ta * pa)), width=2)
            gfx.draw_text(ov, (cx1, cy0 - 40), f"趋势：每10年 −{abs(b * 10 / np.mean([self.sep[y] for y in range(1981, 2011)]) * 100):.0f}%", f["tag"],
                          fill=(255, 200, 140, int(255 * ta * pa)), anchor="rt", shadow=(0, 2, 4, 0.6))
            d.line([(cx1 - 250, cy0 - 25), (cx1 - 230, cy0 - 25)], fill=(255, 190, 120, int(200 * ta * pa)), width=2)
        if len(pts) >= 2:
            glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(glow).line(pts, fill=(140, 210, 255, 200), width=8, joint="curve")
            ov.alpha_composite(gfx.gaussian_glow(glow, 5, 0.8))
            d.line(pts, fill=(185, 228, 255, A(1)), width=3, joint="curve")
        for (x, y) in pts[:-1] if len(pts) > 1 else []:
            d.ellipse([x - 2.2, y - 2.2, x + 2.2, y + 2.2], fill=(210, 238, 255, A(0.9)))
        if pts:
            x, y = pts[-1]
            d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 255, 255, A(1)))
        # 2012 record low marker
        ra = gfx.ease_out_cubic(gfx.ramp(t, T["s3"] + 0.3, T["s3"] + 1.0))
        if ra > 0 and yf >= 2012:
            x, y = X(2012), Y(self.sep[2012])
            pulse = 0.5 + 0.5 * math.sin((t - T["s3"]) * 5.0)
            rr = 9 + 10 * (1 - ra) + 3 * pulse * (t < T["s4"])
            d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=(255, 120, 90, int(255 * ra)), width=3)
            d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 120, 90, int(255 * ra)))
            d.line([(x, y + rr + 2), (x, cy1 - 4)], fill=(255, 120, 90, int(120 * ra)), width=1)
            gfx.draw_text(ov, (x - 14, y + 30 + 8 * (1 - ra)), "2012 · 有记录以来最低", f["tag"], fill=(255, 150, 120, int(255 * ra)),
                          anchor="rt", shadow=(0, 2, 4, 0.7))
        # s4: comparison
        ca = gfx.ease_out_cubic(gfx.ramp(t, T["s4"] + 3.4, T["s4"] + 4.4))
        if ca > 0:
            y0 = 832 + 10 * (1 - ca)
            pct = (self.a15 / self.a80 - 1) * 100
            gfx.draw_text(ov, (X0 - 4, y0), f"−{abs(pct):.0f}%", f["big"], fill=(255, 190, 130, int(255 * ca)), shadow=(0, 3, 8, 0.6))
            gfx.draw_text(ov, (X0 + 250, y0 + 26), "2015–2024年均值", f["cap"], fill=(235, 245, 255, int(240 * ca)))
            gfx.draw_text(ov, (X0 + 250, y0 + 58), "对比 1979–1988年均值", f["cap"], fill=(190, 215, 235, int(230 * ca)))
        # legend (bottom-left) + source
        la = gfx.ease_in_out(gfx.ramp(t, T["s4"] + 2.8, T["s4"] + 3.8))
        lx, ly = X0, 990
        if la > 0:
            for k in range(4):
                d.line([(lx + k * 14, ly), (lx + k * 14 + 8, ly)], fill=(255, 160, 64, int(255 * la)), width=4)
            gfx.draw_text(ov, (lx + 64, ly), "1979–1988年 9月中位冰缘线", f["small"], fill=(255, 215, 170, int(255 * la)), anchor="lm", shadow=(0, 1, 3, 0.8))
        gfx.draw_text(ov, (lx, ly + 38), "数据：NOAA/NSIDC 海冰密集度气候数据记录 CDR v4（9月月均，密集度≥15%）", f["src"],
                      fill=(200, 220, 235, A(0.75)), anchor="lm", shadow=(0, 1, 3, 0.8))


def main():
    tex, sdir, ext_json, out = sys.argv[1:5]
    if len(sys.argv) > 5:
        T.update(json.load(open(sys.argv[5])))
    S = Seq(tex, sdir, ext_json)
    if out.startswith("still:"):
        _, ts, path = out.split(":", 2)
        for tt in ts.split(","):
            img = S.frame(float(tt))
            Image.fromarray(gfx.to_uint8(img)).save(path.replace("%t", tt))
        return
    n = int(round(T["end"] * FPS))
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for i in range(n):
        img = S.frame(i / FPS)
        a = gfx.ease_in_out(gfx.ramp(i / FPS, 0, 0.5))  # fade from black at head
        ff.stdin.write(gfx.to_uint8(img * a).tobytes())
    ff.stdin.close(); ff.wait()


if __name__ == "__main__":
    main()
