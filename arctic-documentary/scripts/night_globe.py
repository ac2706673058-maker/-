"""Polar-night sequence: the globe turns while the season moves from the September equinox to the December
solstice; the Arctic slips into darkness (sunlight computed in world space from the solar declination).

usage: night_globe.py <earth_tex.png> <out.mp4|still:T,T:out_%t.jpg>
Sequence time 0 = chapter-3 card (203.0 s in the film); n1 at 4.4 s, n2 at 8.8 s, ends 15.6 s.
"""
import datetime, math, os, subprocess, sys
import numpy as np, cv2
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gfx, globe
from gfx import W, H, FPS

DUR = 15.6
T_SEASON0, T_SEASON1 = 4.4, 14.0
D2R = math.pi / 180


def decl(t):
    k = gfx.ease_in_out(gfx.ramp(t, T_SEASON0, T_SEASON1))
    return -23.44 * k, k


def frame(tex_path, t):
    tex = globe.texture(tex_path)
    th, tw = tex.shape[:2]
    dlt, k = decl(t)
    zoom = gfx.ease_in_out_cubic(gfx.ramp(t, 12.6, DUR))
    lat0 = 34 + 26 * zoom
    lonc = 40 - 16 * t                          # Earth turns eastward under a fixed camera
    R = 440 * (1 + 0.55 * zoom)
    cx, cy = W / 2, 560 + 210 * zoom
    lat, lon, z, inside = globe.inverse(lat0, lonc, R, cx, cy)
    mx = ((lon + 180) / 360 * tw - 0.5).astype(np.float32)
    my = ((90 - lat) / 180 * th - 0.5).astype(np.float32)
    col = cv2.remap(tex, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
    la, lo = lat * D2R, lon * D2R
    lam_s = (lonc + 62) * D2R
    cos_t = (np.cos(la) * np.cos(lo) * math.cos(dlt * D2R) * math.cos(lam_s) + np.cos(la) * np.sin(lo) * math.cos(dlt * D2R) * math.sin(lam_s)
             + np.sin(la) * math.sin(dlt * D2R))
    day = np.clip((cos_t + 0.12) / 0.24, 0, 1); day = day * day * (3 - 2 * day)
    lit = col * (0.22 + 1.0 * np.clip(cos_t, 0, 1) ** 0.55)[..., None]
    night = col * 0.035 + np.array([0.004, 0.009, 0.022], np.float32)
    twilight = np.exp(-((cos_t + 0.02) / 0.08) ** 2)[..., None] * np.array([0.045, 0.028, 0.022], np.float32)
    img = night * (1 - day[..., None]) + lit * day[..., None] + twilight * 0.6
    xs, ys = globe.grid()
    u, v = (xs - cx) / R, (cy - ys) / R
    r = np.sqrt(u * u + v * v)
    rim = np.clip(1 - z, 0, 1) ** 2.0
    atm = np.array([0.35, 0.62, 1.0], np.float32)
    # atmosphere glows only where sunlit (approximate with the day factor at the limb)
    img = img * (1 - 0.5 * rim[..., None]) + atm * (0.5 * rim * (0.15 + 0.85 * day))[..., None]
    sky = globe.stars()[400:400 + H, 900:900 + W] * 0.9
    # sunlit side of the limb glow: screen-space direction of the sun (to the right)
    side = np.clip(0.25 + 0.75 * (u / np.maximum(r, 1e-6)), 0, 1)
    glow = np.exp(-np.maximum(r - 1, 0) / 0.04) * (r > 1) * side
    outside = sky + atm * (glow * 0.8)[..., None]
    edge = np.clip((1 - r) * R + 0.5, 0, 1)[..., None]
    out = (np.where(inside[..., None], img, outside) * edge + outside * (1 - edge)).astype(np.float32)
    # overlays: Arctic Circle, pole, date, labels
    ov = np.zeros((H * 2, W * 2, 4), np.uint8)
    ca = gfx.ease_in_out(gfx.ramp(t, 6.0, 7.4))
    if ca > 0:
        globe.draw_circle_lat(ov, 66.56, lat0, lonc, R, cx, cy, progress=1.0, color=(170, 225, 255, int(200 * ca)), width=2.2, start=-180)
    ovi = Image.fromarray(cv2.resize(ov, (W, H), interpolation=cv2.INTER_AREA), "RGBA")
    gfx.over(out, ovi)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    da = gfx.ease_out_cubic(gfx.ramp(t, 3.7, 4.5)) * (1 - gfx.ease_in_out(gfx.ramp(t, 14.8, 15.5)))
    if da > 0:
        day0 = datetime.date(2025, 9, 23)
        dd = day0 + datetime.timedelta(days=int(round(89 * k)))
        lab = "秋分" if k < 0.02 else ("冬至" if k > 0.985 else "")
        f_date = gfx.font("sans", "Light", 66); f_lab = gfx.font("sans", "Medium", 32); f_sm = gfx.font("sans", "Regular", 24)
        gfx.draw_text(txt, (140, 120), f"{dd.month}月{dd.day}日", f_date, fill=(240, 248, 255, int(255 * da)), shadow=(0, 2, 6, 0.6))
        if lab:
            gfx.draw_text(txt, (140, 212), lab, f_lab, fill=(255, 214, 150, int(255 * da)), tracking=8, shadow=(0, 2, 4, 0.6))
        gfx.draw_text(txt, (140, 262), f"太阳直射点 {abs(dlt):.1f}°{'S' if dlt < -0.05 else ''}", f_sm, fill=(190, 215, 235, int(220 * da)),
                      shadow=(0, 2, 4, 0.6))
    pa = gfx.ease_out_cubic(gfx.ramp(t, 10.2, 11.2))
    if pa > 0:
        px, py, pc = globe.forward(np.array([90.0]), np.array([0.0]), lat0, lonc, R, cx, cy)
        d = ImageDraw.Draw(txt)
        d.ellipse([px[0] - 4, py[0] - 4, px[0] + 4, py[0] + 4], fill=(255, 255, 255, int(255 * pa)))
        f_pole = gfx.font("sans", "Medium", 30)
        gfx.draw_text(txt, (px[0] + 18, py[0] - 6), "北极点 · 极夜", f_pole, fill=(255, 255, 255, int(255 * pa)), anchor="lm", shadow=(0, 2, 5, 0.8))
    gfx.over(out, txt)
    return out


def main():
    tex, out = sys.argv[1], sys.argv[2]
    if out.startswith("still:"):
        _, ts, path = out.split(":", 2)
        for tt in ts.split(","):
            Image.fromarray(gfx.to_uint8(frame(tex, float(tt)))).save(path.replace("%t", tt))
        return
    n = int(round(DUR * FPS))
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for i in range(n):
        ff.stdin.write(gfx.to_uint8(frame(tex, i / FPS)).tobytes())
    ff.stdin.close(); ff.wait()


if __name__ == "__main__":
    main()
