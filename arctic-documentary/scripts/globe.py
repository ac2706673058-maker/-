"""Orthographic globe renderer (numpy + cv2.remap) with atmosphere, stars and map overlays."""
import math, os, sys, subprocess, numpy as np, cv2
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gfx
from gfx import W, H, FPS

D2R = math.pi / 180
_tex = None
_stars = None
_grid = None


def texture(path):
    global _tex
    if _tex is None:
        t = cv2.cvtColor(cv2.imread(path, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        _tex = t.astype(np.float32) / 255.0
    return _tex


def stars():
    global _stars
    if _stars is None:
        rng = np.random.default_rng(7)
        s = np.zeros((2600, 4200), np.float32)
        n = 2600
        ys, xs = rng.integers(0, 2600, n), rng.integers(0, 4200, n)
        mag = rng.random(n) ** 6
        s[ys, xs] = 0.15 + 0.85 * mag
        s = cv2.GaussianBlur(s, (0, 0), 0.7) * 3.0
        big = rng.random(n) > 0.985
        s2 = np.zeros_like(s)
        s2[ys[big], xs[big]] = 1.0
        s += cv2.GaussianBlur(s2, (0, 0), 2.2) * 6
        tint = np.stack([s * 0.9, s * 0.95, s * 1.05], -1)
        _stars = np.clip(tint, 0, 1)
    return _stars


def grid():
    global _grid
    if _grid is None:
        ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
        _grid = (xs, ys)
    return _grid


def inverse(lat0, lon0, R, cx, cy):
    """Per-pixel lat/lon (deg) for orthographic view; returns lat, lon, z(cos c), inside mask."""
    xs, ys = grid()
    u = (xs - cx) / R
    v = (cy - ys) / R
    rho2 = u * u + v * v
    inside = rho2 <= 1.0
    rho = np.sqrt(np.minimum(rho2, 1.0))
    z = np.sqrt(np.maximum(0.0, 1.0 - rho2))  # cos c
    p0, l0 = lat0 * D2R, lon0 * D2R
    sinc = rho
    with np.errstate(invalid="ignore", divide="ignore"):
        lat = np.arcsin(np.clip(z * math.sin(p0) + np.where(rho > 0, v * sinc * math.cos(p0) / np.maximum(rho, 1e-9), 0), -1, 1))
        lon = l0 + np.arctan2(u * sinc, rho * z * math.cos(p0) - v * sinc * math.sin(p0))
    return lat / D2R, (lon / D2R + 540) % 360 - 180, z, inside


def forward(lat, lon, lat0, lon0, R, cx, cy):
    """Screen xy for lat/lon arrays; visible where cos c > 0."""
    p, l = np.asarray(lat) * D2R, np.asarray(lon) * D2R
    p0, l0 = lat0 * D2R, lon0 * D2R
    x = R * np.cos(p) * np.sin(l - l0)
    y = R * (math.cos(p0) * np.sin(p) - math.sin(p0) * np.cos(p) * np.cos(l - l0))
    cosc = math.sin(p0) * np.sin(p) + math.cos(p0) * np.cos(p) * np.cos(l - l0)
    return cx + x, cy - y, cosc


def render(tex_path, lat0, lon0, R, cx=W / 2, cy=H / 2, star_off=(0, 0), light=(-0.45, 0.55, 0.70), exposure=1.0):
    tex = texture(tex_path)
    th, tw = tex.shape[:2]
    lat, lon, z, inside = inverse(lat0, lon0, R, cx, cy)
    mx = ((lon + 180) / 360 * tw - 0.5).astype(np.float32)
    my = ((90 - lat) / 180 * th - 0.5).astype(np.float32)
    col = cv2.remap(tex, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
    # lambert shading in view space (normal = (u, v, z))
    xs, ys = grid()
    u, v = (xs - cx) / R, (cy - ys) / R
    L = np.array(light, np.float32); L /= np.linalg.norm(L)
    ndl = np.clip(u * L[0] + v * L[1] + z * L[2], 0, 1)
    shade = 0.30 + 0.85 * ndl ** 0.8
    rim = np.clip(1 - z, 0, 1) ** 2.2
    atm = np.array([0.35, 0.62, 1.0], np.float32)
    img = col * shade[..., None] * exposure
    img = img * (1 - 0.55 * rim[..., None]) + atm * (0.55 * rim)[..., None]
    # outside the disk: stars + glow
    sf = stars()
    sx0 = int(star_off[0]) % (sf.shape[1] - W)
    sy0 = int(star_off[1]) % (sf.shape[0] - H)
    sky = sf[sy0:sy0 + H, sx0:sx0 + W] * 0.85
    r = np.sqrt(u * u + v * v)
    glow = np.exp(-np.maximum(r - 1, 0) / 0.045) * (r > 1)
    glow2 = np.exp(-np.maximum(r - 1, 0) / 0.18) * (r > 1) * 0.25
    out = np.where(inside[..., None], img, sky + atm * (glow * 0.75 + glow2)[..., None])
    # anti-aliased disk edge
    edge = np.clip((1 - r) * R + 0.5, 0, 1)[..., None]
    out = out * edge + (sky + atm * (glow * 0.75 + glow2)[..., None]) * (1 - edge) if R > 0 else out
    return np.clip(out, 0, 1).astype(np.float32)


# ---------------------------------------------------------------- overlays
def draw_circle_lat(ov, latc, lat0, lon0, R, cx, cy, progress=1.0, color=(170, 225, 255, 255), dash=True, width=2.0, start=-140):
    """Draw a parallel (latitude circle) as dashed AA line onto RGBA numpy canvas (2x supersampled)."""
    s = 2
    lons = np.linspace(start, start + 360 * progress, max(2, int(720 * progress)))
    x, y, c = forward(np.full_like(lons, latc), lons, lat0, lon0, R, cx, cy)
    pts = np.stack([x * s, y * s], 1)
    seg = 6 if dash else 1
    for i in range(len(pts) - 1):
        if c[i] <= 0.02 or c[i + 1] <= 0.02:
            continue
        if dash and (i // seg) % 2 == 1:
            continue
        p1 = tuple(np.round(pts[i] * 16).astype(int))
        p2 = tuple(np.round(pts[i + 1] * 16).astype(int))
        cv2.line(ov, p1, p2, color, int(width * s), cv2.LINE_AA, shift=4)
    return pts[-1] / s if len(pts) else None


def render_map_sequence(tex_path, out_mp4, dur, labels=True):
    """Opening map: globe from space rotates to the North Pole, Arctic Circle draws, labels appear."""
    n = int(round(dur * FPS))
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-pix_fmt", "yuv420p", out_mp4], stdin=subprocess.PIPE)
    LAB = [  # zh, en, lat, lon, t_in, dx, dy
        ("北冰洋", "ARCTIC OCEAN", 84.0, 175.0, 3.4, 0, 0),
        ("格陵兰", "GREENLAND", 74.0, -42.0, 0.0, 0, 0),
        ("斯瓦尔巴群岛", "SVALBARD", 78.6, 17.0, 0.45, 0, 0),
        ("西伯利亚", "SIBERIA", 69.0, 110.0, 0.9, 0, 0),
        ("阿拉斯加", "ALASKA", 66.0, -153.0, 1.35, 0, 0),
        ("加拿大北极群岛", "CANADIAN ARCTIC ARCHIPELAGO", 74.5, -98.0, 1.8, 0, 0),
    ]
    T_ROT0, T_ROT1 = 0.8, 6.5      # globe turns to the pole
    T_CIRC = 5.9                    # m1 "北极圈…" starts ~6.0s
    T_LAB = 10.6                    # m2 starts ~10.4s: regions, then 北冰洋
    T_OCEAN = 14.0
    T_TEMP = 16.3                   # m3 "冬季…零下四十度"
    f_zh = gfx.font("sans", "Medium", 36)
    f_en = gfx.font("sans", "Regular", 15)
    f_big = gfx.font("serif", "SemiBold", 52)
    f_tag = gfx.font("sans", "Medium", 28)
    for i in range(n):
        t = i / FPS
        k = gfx.ease_in_out_cubic(gfx.ramp(t, T_ROT0, T_ROT1))
        lat0 = 22 + (90 - 22) * k
        lon0 = -18 + (-45 + 18) * k + 2.0 * t * (1 - k)
        R = 430 * (1100 / 430) ** gfx.ease_in_out_cubic(gfx.ramp(t, T_ROT0 + 0.6, T_ROT1 + 0.6))
        R *= 1 + 0.008 * max(0, t - T_ROT1)  # slow continued push-in
        frame = render(tex_path, lat0, lon0, R, star_off=(800 + 40 * t + 300 * k, 600 + 220 * k))
        # ---- overlays (2x canvas for anti-aliasing)
        if t > T_CIRC:
            ov = np.zeros((H * 2, W * 2, 4), np.uint8)
            pr = gfx.ease_in_out_cubic(gfx.ramp(t, T_CIRC, T_CIRC + 2.4))
            draw_circle_lat(ov, 66.56, lat0, lon0, R, W / 2, H / 2, progress=pr, width=3.0)
            # pole marker
            px, py, pc = forward(np.array([90.0]), np.array([0.0]), lat0, lon0, R, W / 2, H / 2)
            a = int(255 * gfx.ease_out_cubic(gfx.ramp(t, T_CIRC + 0.8, T_CIRC + 1.6)))
            if a > 0:
                cv2.circle(ov, (int(px[0] * 32), int(py[0] * 32)), 7 * 16, (255, 255, 255, a), 3, cv2.LINE_AA, shift=4)
                cv2.circle(ov, (int(px[0] * 32), int(py[0] * 32)), 2 * 16, (255, 255, 255, a), -1, cv2.LINE_AA, shift=4)
            ovi = Image.fromarray(cv2.resize(ov, (W, H), interpolation=cv2.INTER_AREA), "RGBA")
            glow = gfx.gaussian_glow(ovi, 4, 1.4)
            gfx.over(frame, glow, 0.6)
            gfx.over(frame, ovi, 1.0)
            # labels
            txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            if a > 0:
                gfx.draw_text(txt, (px[0] + 16, py[0] - 4), "北极点", f_tag, fill=(255, 255, 255, a), anchor="lm", shadow=(0, 2, 3, 0.7))
            # Arctic circle tag along the circle (lower-right)
            ca = gfx.ease_out_cubic(gfx.ramp(t, T_CIRC + 1.8, T_CIRC + 2.6))
            if ca > 0:
                qx, qy, qc = forward(np.array([66.56]), np.array([60.0]), lat0, lon0, R, W / 2, H / 2)
                gfx.draw_text(txt, (qx[0] + 14, qy[0] + 8), "北极圈 66.5°N", f_tag, fill=(190, 232, 255, int(255 * ca)), anchor="lt", shadow=(0, 2, 3, 0.7))
            if labels:
                for zh, en, la, lo, tin, dx, dy in LAB:
                    al = gfx.ease_out_cubic(gfx.ramp(t, T_LAB + tin, T_LAB + tin + 0.7))
                    if al <= 0:
                        continue
                    lx, ly, lc = forward(np.array([la]), np.array([lo]), lat0, lon0, R, W / 2, H / 2)
                    if lc[0] <= 0.05:
                        continue
                    yoff = 10 * (1 - al)
                    if zh == "北冰洋":
                        al = gfx.ease_out_cubic(gfx.ramp(t, T_OCEAN, T_OCEAN + 1.2))
                        gfx.draw_text(txt, (lx[0], ly[0] + yoff), zh, f_big, fill=(235, 246, 255, int(235 * al)), anchor="mm", tracking=18, shadow=(0, 3, 6, 0.6))
                        gfx.draw_text(txt, (lx[0], ly[0] + 46 + yoff), en, f_en, fill=(200, 225, 245, int(200 * al)), anchor="mm", tracking=6)
                    else:
                        gfx.draw_text(txt, (lx[0], ly[0] + yoff), zh, f_zh, fill=(255, 255, 255, int(255 * al)), anchor="mm", tracking=3, shadow=(0, 2, 4, 0.75))
                        gfx.draw_text(txt, (lx[0], ly[0] + 31 + yoff), en, f_en, fill=(215, 230, 245, int(210 * al)), anchor="mm", tracking=4, shadow=(0, 1, 2, 0.6))
            ta = gfx.ease_out_cubic(gfx.ramp(t, T_TEMP, T_TEMP + 0.9))
            if ta > 0:
                f_num = gfx.font("sans", "Thin", 120)
                f_cap = gfx.font("sans", "Regular", 22)
                x0, y0 = 1545, 790 + 14 * (1 - ta)
                gfx.draw_text(txt, (x0, y0), "−40°C", f_num, fill=(235, 245, 255, int(255 * ta)), anchor="mm", shadow=(0, 3, 8, 0.7))
                gfx.draw_text(txt, (x0, y0 + 84), "冬季最低气温可降至", f_cap, fill=(200, 222, 240, int(230 * ta)), anchor="mm", tracking=4, shadow=(0, 2, 4, 0.7))
                d = ImageDraw.Draw(txt)
                lw = int(170 * gfx.ease_out_cubic(gfx.ramp(t, T_TEMP + 0.2, T_TEMP + 1.2)))
                d.line([(x0 - lw, y0 + 62), (x0 + lw, y0 + 62)], fill=(170, 225, 255, int(200 * ta)), width=2)
            gfx.over(frame, txt)
        ff.stdin.write(gfx.to_uint8(frame).tobytes())
    ff.stdin.close(); ff.wait()


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "still":
        lat0, lon0, R = float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
        img = render(sys.argv[2], lat0, lon0, R)
        Image.fromarray(gfx.to_uint8(img)).save(sys.argv[6])
    elif cmd == "map":
        render_map_sequence(sys.argv[2], sys.argv[3], float(sys.argv[4]))
